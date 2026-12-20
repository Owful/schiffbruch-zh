"""Bake Stillshore one-shots with numpy + pygame-ce. Runtime needs only WAVs.
Run with the path of Kenney RPG Audio's Audio directory as the first argument.
"""
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import wave

import numpy as np
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "bin" / "sounds"
RATE = 44100
TAU = 2*np.pi
SOURCE = None


@lru_cache(None)
def read(name):
    path = DEST/name if "." in name else SOURCE/(name+".ogg")
    a = pg.sndarray.array(pg.mixer.Sound(str(path))).mean(axis=1)/32768
    return a - a.mean()


def fade(a, attack=.006, release=.035):
    t = np.arange(a.shape[-1])/RATE
    return a*np.minimum(1,t/attack)*np.minimum(1,t[::-1]/release)


class Take:
    def __init__(self, name, seconds):
        self.name = name
        self.a = np.zeros((round(seconds*RATE),2))
        self.rng = np.random.default_rng(int(sha256(name.encode()).hexdigest()[:8],16))
        self.sources = set()

    def add(self, time, samples, gain):
        start = round(time*RATE)
        a = samples[:len(self.a)-start]
        if len(a)<32:
            return
        pan = self.rng.uniform(-.15,.15)
        self.a[start:start+len(a)] += a[:,None]*gain*np.array([1-pan,1+pan])

    def clip(self,time,name,gain=1,pitch=1,length=.65,offset=0):
        a = read(name)
        start = round(offset*RATE)
        t = start+np.arange(round(length*RATE))*pitch
        a = np.interp(t[t<len(a)],np.arange(len(a)),a)
        if len(a)<32:
            raise ValueError(name)
        self.sources.add(name if "." in name else "Kenney RPG Audio/"+name+".ogg")
        self.add(time,fade(a,.003,.045),gain/(np.max(abs(a))+.0001))

    def texture(self,time,seconds,gain,lo,hi,grain=60):
        # Broad friction with individual dry grains and an uneven hand stroke.
        n = round(seconds*RATE)
        w = self.rng.normal(size=n)
        bins = np.fft.rfftfreq(n,1/RATE)
        spectrum = (1-np.exp(-(bins/lo)**2))*np.exp(-(bins/hi)**2)
        w = np.fft.irfft(np.fft.rfft(w)*spectrum,n=n)
        t = np.arange(n)/n
        strength = self.rng.uniform(.15,1,max(3,int(grain*seconds)))
        envelope = np.interp(t,np.linspace(0,1,len(strength)),strength)
        w *= np.sin(np.pi*t)**1.2*envelope
        self.add(time,w,gain/np.max(abs(w)))
        self.sources.add("synthesized friction")

    def tap(self,time,hz,gain,decay=.025):
        t = np.arange(round(7*decay*RATE))/RATE
        a = sum(b*np.sin(t*TAU*hz*ratio) for b,ratio in [(1,1),(.56,1.61),(.27,2.82)])
        a = a*np.exp(-t/decay)+self.rng.normal(size=len(t))*np.exp(-t/.0024)
        self.add(time,fade(a,.0005,.01),gain/np.max(abs(a)))
        self.sources.add("synthesized resonances")

    def save(self, label, assets):
        samples = fade(self.a.T,.004,.05).T
        rms = np.sqrt(np.mean(samples**2))
        peak = np.max(abs(samples))
        # Quiet hand work stays below the foreground woodcutting accents.
        samples *= min(.65/peak,.065/rms)
        samples = np.round(samples*32767).astype("<i2")
        path = DEST/("field_"+self.name+".wav")
        with wave.open(str(path),"wb") as out:
            out.setparams((2,2,RATE,0,"NONE","NONE"))
            out.writeframes(samples.tobytes())
        a = samples.astype(float)/32768
        db = lambda x:round(float(20*np.log10(x)),2)
        assets.append(dict(file=path.name,purpose=label,sources=sorted(self.sources),
                           loop=False,seconds=round(len(a)/RATE,3),peak_dbfs=db(np.max(abs(a))),
                           rms_dbfs=db(np.sqrt(np.mean(a*a))),sha256=sha256(path.read_bytes()).hexdigest(),
                           license="CC0-1.0"))


def terrain(assets):
    for surface in ("sand","forest","grass","water","rock"):
        for v in (0,1):
            for action in ("search","gather"):
                short = action=="gather"
                a = Take(f"{action}_{surface}_{v}",.61 if short else 1.67)
                strokes = [.01] if short else [.01,.49+v*.06,1.08-v*.04]
                for k,start in enumerate(strokes):
                    r = a.rng
                    pitch = r.uniform(.89,1.13)
                    length = r.uniform(.31,.47)
                    gain = (1.,.68,.88)[k]
                    if surface=="sand":
                        a.clip(start,"schaufeln.wav",gain*.46,pitch*.84,length,.11+v*.09)
                        a.texture(start,length,gain*.66,520,5200,110)
                        for i in range(17):
                            a.tap(start+r.uniform(.1,.35),r.uniform(450,2700),r.uniform(.03,.13),.0025)
                    elif surface=="forest":
                        a.clip(start,"footstep0"+str(k+v*3),gain*.61,pitch*.88)
                        a.clip(start+.07,"bookFlip"+str((k+v)%3+1),gain*.34,pitch*.83,.37)
                        a.texture(start,.37,.44,1400,8000,64)
                        a.tap(start+.22,r.uniform(260,390),.42,.012)
                        a.clip(start+.19,"chop",.18,pitch*1.4,.14)
                    elif surface=="grass":
                        a.clip(start,"cloth"+str(k+v+1),gain*.52,pitch*1.22,.39)
                        a.texture(start,length,.34,850,4200,28)
                        for i in range(6):
                            a.texture(start+r.uniform(.05,.32),.10,r.uniform(.1,.23),2300,7900,20)
                    elif surface=="water":
                        a.clip(start,"fill.wav",gain*.74,pitch*.93,length,.18+k*.3+v*.15)
                        a.clip(start,"fluss.ogg",.22,.95,length+.09,4+k+v)
                        a.clip(start+.04,"platsch.wav",.33,pitch*1.14,.34,.20+v*.12)
                        a.tap(start+.35,r.uniform(730,970),.11,.014)
                    else:
                        a.clip(start,"schaufeln.wav",.47,pitch*1.21,.3,.18)
                        a.texture(start,.29,.4,600,3200)
                        for i in range(6):
                            a.tap(start+r.uniform(.05,.39),r.uniform(400,1230),r.uniform(.18,.52),.013)
                a.save(action+" / "+surface,assets)


def accent(assets):
    for name,duration in [("pebble",.29),("twig",.32),("pluck",.3),
                          ("hand",.32),("sweep",.23),("scoop",.23)]:
        a = Take(name,duration)
        if name=="pebble":
            a.tap(.02,1250,.62,.018)
            a.tap(.094,834,.49,.023)
            a.clip(.01,"metalClick",.27,.69,.2)
        elif name=="twig":
            a.tap(.04,315,.6,.021)
            a.clip(.018,"chop",.63,1.13)
            a.tap(.12,225,.42)
        elif name=="pluck":
            a.clip(.01,"cloth3",.5,1.28)
            a.texture(.03,.14,.5,1700,6900)
            a.tap(.10,465,.29,.013)
        else:
            a.texture(.001,.19,.51,180,2900 if name=="sweep" else 1650,14)
            a.clip(.03,"cloth4",.44,1.55)
            if name=="scoop":
                a.clip(.09,"schaufeln.wav",.53,1.19,.13,.27)
            if name=="hand":
                a.clip(.15,"dropLeather",.46,1.22)
        a.save(name,assets)

# Recipe number, duration, then a short score of time / gesture pairs.
SCORES = {
    146:(3.82,".02 wood .42 chip .76 chip 1.28 chip 1.87 grind 2.64 bind 3.25 seat"),
    148:(3.86,".02 stone .40 grind 1.09 grind 1.86 scrape 2.57 bind 3.19 wood 3.55 tap"),
    150:(3.81,".02 shave .71 shave 1.37 flex 2.03 twine 2.47 twine 3.06 bind 3.50 line"),
    156:(3.78,".02 fold .56 twine 1.11 bind 1.87 fold 2.28 twine 2.94 tension 3.49 swish"),
    151:(4.85,".02 stone .48 seat 1.01 seat 1.39 seat 2.04 grind 2.86 bind 3.48 tension 4.01 seat 4.36 wood"),
    154:(4.83,".02 wood .5 shave 1.27 shave 1.83 shave 2.58 scrape 3.24 scrape 3.88 bind 4.44 tap"),
    153:(4.77,".02 straw .46 grind 1.31 grind 2.04 grind 2.79 spark 3.26 spark 3.67 spark 4.03 ember"),
    180:(2.87,".02 fold .54 fold 1.16 twine 1.64 tension 2.24 hollow 2.54 tap"),
    181:(2.87,".02 fold .47 rip 1.13 fold 1.53 rip 2.07 fold 2.40 bind"),
    200:(1.68,".02 pluck .35 mash .64 mash .93 mash 1.30 shell"),
    201:(1.69,".02 fold .28 ember .64 sizzle 1.17 fold"),
    202:(1.71,".02 wood .28 straw .64 resin 1.05 bind 1.44 tap"),
    203:(3.08,".02 straw .48 weave .85 weave 1.31 straw 1.92 weave 2.32 weave 2.73 fold"),
    204:(3.07,".02 flex .52 twine .89 weave 1.28 flex 1.86 weave 2.21 bind 2.68 tension"),
    205:(3.06,".02 stone .41 grind 1.14 tap 1.48 resin 1.91 bind 2.53 spark 2.78 spark"),
    206:(1.66,".02 wood .46 shell .73 twine 1.21 shell 1.37 tap"),
    207:(3.08,".02 shell .44 bell 1.07 twine 1.53 bind 2.10 shell 2.49 bell"),
    214:(3.05,".02 wood .38 flex .98 bind 1.49 weave 1.95 weave 2.32 tension 2.78 swish"),
    215:(3.08,".02 straw .36 flex .88 twine 1.26 weave 1.68 twine 2.16 bind 2.67 swish"),
    217:(1.7,".02 shell .25 ember .48 sizzle .91 sizzle 1.29 shell"),
    224:(1.79,".01 wood .28 resin .64 twine .97 bind 1.31 straw 1.48 seat"),
    225:(1.75,".03 swish .26 ember .51 sizzle 1.01 sizzle 1.39 fold"),
    220:(3.12,".02 shell .29 pluck .62 twine 1.02 weave 1.36 weave 1.78 bind 2.18 shell 2.52 line 2.65 bell"),
}
# Clip, level, playback rate, duration, start offset.
LAYERS = {
    "wood": ("chop",.64,.78,.32,0), "seat": ("hammer.wav",.78,.85,.44,0),
    "bind": ("handleSmallLeather2",.55,.85,.41,0), "fold": ("cloth1",.54,1.1,.47,0),
    "tension": ("clothBelt",.57,1.16,.46,.06), "flex": ("creak3",.38,1.12,.44,0),
    "twine": ("clothBelt2",.52,1.27,.36,.12), "shave": ("knifeSlice2",.39,.78,.5,.03),
    "grind": ("schaufeln.wav",.37,.8,.57,.16), "weave": ("cloth3",.43,1.32,.35,0),
    "straw": ("bookFlip1",.39,1.02,.41,.05), "pluck": ("bookFlip3",.4,1.34,.31,0),
    "mash": ("dropLeather",.36,1.17,.24,0), "swish": ("cloth2",.33,1.25,.36,0),
    "resin": ("handleSmallLeather",.53,.68,.45,0), "rip": ("cloth4",.42,1.26,.39,0),
    "stone": ("metalLatch",.35,.61,.27,0), "spark": ("metalClick",.37,1.35,.18,.02),
    "shell": ("handleCoins2",.23,.85,.22,0), "scrape": ("knifeSlice",.27,.68,.44,.08),
    "bell": ("metalPot2",.2,1.38,.5,.04), "ember": ("feuer.ogg",.45,1,.74,2.1),
}
RESONANCE = {"wood":(221,.54,.04),"seat":(171,.41,.045),"tap":(390,.61,.02),
             "hollow":(186,.56,.067),"stone":(650,.49,.023),"chip":(1160,.65,.017),
             "line":(524,.25,.045),"bell":(1180,.26,.081),"mash":(160,.4,.02),
             "shell":(1430,.39,.022),"spark":(2100,.39,.011),"resin":(275,.19,.013)}
RUB = {"straw":(.38,.37,1700,7300),"grind":(.56,.53,480,3500),"shave":(.4,.57,830,4900),
       "weave":(.26,.36,1560,6700),"chip":(.071,.29,980,8000),"swish":(.28,.47,130,2100),
       "scrape":(.43,.49,780,5500),"sizzle":(.68,.42,1800,8400),"rip":(.29,.46,620,5200)}


def craft(assets):
    for item,(duration,score) in SCORES.items():
        a = Take("craft_"+str(item),duration)
        parts = iter(score.split())
        for stamp,key in zip(parts,parts):
            t = float(stamp)
            pitch = a.rng.uniform(.92,1.08)
            if key in LAYERS:
                name,gain,p,d,o = LAYERS[key]
                a.clip(t,name,gain,p*pitch,d,o)
            if key in RESONANCE:
                hz,gain,decay = RESONANCE[key]
                a.tap(t+.029,hz*pitch,gain,decay)
            if key in RUB:
                a.texture(t,*RUB[key])
            if key in ("rip","sizzle","scrape"):
                for i in range(18):
                    a.tap(t+a.rng.uniform(.02,.26),a.rng.uniform(740,2900),.105,.003)
        a.save("craft / "+str(item),assets)


if __name__=="__main__":
    SOURCE = Path(sys.argv[1])
    pg.mixer.init(RATE,-16,2)
    manifest = ROOT/"audio-manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    base = [a for a in data["assets"] if not a["file"].startswith("field_")]
    assets = []
    terrain(assets)
    accent(assets)
    craft(assets)
    data["assets"] = base+assets
    manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for key in ("seconds","peak_dbfs","rms_dbfs"):
        print(key,min(a[key] for a in assets),max(a[key] for a in assets))
    print("Generated",len(assets),"files")
