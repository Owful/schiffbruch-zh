"""Offline renderer for Stillshore. Requires numpy and ffmpeg, no samples."""
import hashlib
import json
import math
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"bin"/"sounds"
SR = 44100
rng = np.random.default_rng(72810)
entries = []


def export(name, stereo, purpose, loop=False):
    src = np.tanh(stereo)
    src = src*.77/max(np.amax(np.abs(src)),.0001)
    raw = np.rint(src*32767).astype("<i2").tobytes()
    path = OUT/name
    if path.suffix==".wav":
        with wave.open(str(path),"wb") as file:
            file.setparams((2,2,SR,0,"NONE","NONE"))
            file.writeframes(raw)
    else:
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-f","s16le","-ar",str(SR),
                        "-ac","2","-i","pipe:0","-c:a","libvorbis","-q:a","4",str(path)],input=raw,check=True)
    entries.append(dict(file=name,purpose=purpose,sources=["python/tools/island_score.py"],loop=loop,
                        seconds=round(len(src)/SR,3),peak_dbfs=-2.27,rms_dbfs=round(10*math.log10(np.mean(src**2)),2),
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),license="Project license"))
    print(name,entries[-1]["seconds"],entries[-1]["rms_dbfs"],flush=True)


def track(length):
    return np.zeros((round(length*SR),2),np.float32)


def put(dst,at,mono,gain=1.,pan=0.):
    i = max(0,round(at*SR))
    n = min(len(mono),len(dst)-i)
    if n>0:
        dst[i:i+n,0] += mono[:n]*gain*math.sqrt(1-pan)
        dst[i:i+n,1] += mono[:n]*gain*math.sqrt(1+pan)


@lru_cache(260)
def note(midi,voice,duration):
    x = np.arange(round(SR*duration))/SR
    w = 2*np.pi*440*2**((midi-69)/12)*x
    sin = np.sin
    if voice=="reed":
        w += .047*sin(2*np.pi*4.6*x)*np.minimum(x*3,1)
        src = sin(w)+.16*sin(2*w)+.086*sin(3*w)+.014*sin(4*w)
        src *= .95+.05*sin(x*11)
        attack,decay,release = .083, .51, .20
    elif voice=="strings":
        src = sum(sin(w*v)+.31*sin(w*v*2)+.19*sin(w*v*3) for v in (1.003,.997,1))*.32
        attack,decay,release = .5,.14,.65
    elif voice=="bass":
        src = sin(w)+.44*sin(2*w)*np.exp(-3*x)+.12*sin(3*w)
        attack,decay,release = .031,1.3,.22
    elif voice=="glass":
        src = sin(w)+.23*sin(w*2.003)+.18*sin(4.018*w)*np.exp(-4*x)
        attack,decay,release = .009,2.45,.38
    elif voice=="keys":
        src = .51*(sin(w)+sin(1.0018*w))+.25*sin(2.001*w)+(.24*sin(3*w)+.12*sin(5.014*w))*np.exp(-5*x)
        attack,decay,release = .013,1.9,.24
    else:
        src = sin(w)+.6*sin(2*w)*np.exp(-2*x)+.45*sin(3*w)*np.exp(-6*x)+.18*sin(4.01*w)*np.exp(-10*x)
        attack,decay,release = .006,3.32,.27
    env = np.minimum(1,x/attack)*np.minimum(1,(duration-x)/release)*np.exp(-decay*x)
    return (src*env).astype(np.float32)


# Key, tempo, diatonic bass line, opening/answer motifs in scale steps.
PIECES = {
 "dawn0":(62,78,"03450240",(2,4,6,5,4,1,2,0),(4,5,7,8,6,4,3,2)),
 "dawn1":(65,82,"50312430",(7,4,2,1,0,1,2,4),(2,5,4,7,5,3,2,1)),
 "day0":(60,98,"05340140",(4,7,8,9,7,4,5,2),(1,4,3,2,5,7,4,0)),
 "day1":(67,105,"30145340",(0,1,2,4,5,4,2,1),(7,5,4,2,3,4,7,8)),
 "day2":(63,92,"02534140",(5,4,7,2,1,4,2,0),(4,8,7,4,2,3,1,2)),
 "dusk0":(65,74,"35250140",(4,3,2,0,-2,0,1,2),(5,7,4,5,3,2,1,0)),
 "dusk1":(64,77,"52031450",(7,5,3,4,1,2,0,-2),(2,1,4,3,5,4,2,1)),
 "night0":(61,66,"03152040",(2,0,-1,0,4,2,1,0),(5,4,2,4,1,0,-1,0)),
 "night1":(63,71,"50320145",(4,5,2,1,0,-2,0,1),(2,4,6,7,5,4,2,0)),
 "rain0":(65,79,"52153415",(5,2,3,1,0,-2,0,2),(2,4,3,1,-1,0,1,-2)),
 "rain1":(62,76,"13525405",(1,2,4,3,2,0,-1,-2),(5,4,2,1,2,0,1,-2)),
 "storm0":(61,86,"52351435",(0,1,2,-2,1,0,-1,-2),(5,2,1,4,3,0,1,-2)),
 "snow0":(66,69,"30125040",(7,4,2,5,4,2,0,1),(2,5,7,5,2,4,1,0)),
}


def render(title,params):
    key,bpm,progression,verse,answer = params
    beat = 60/bpm
    day = title.startswith("day")
    quiet = title.startswith(("night","rain","snow"))
    bars = 24 if day else 16
    period = round(beat*4*bars*SR)
    # Render into padding, then fold both the pickup and the final reverb over
    # the downbeat. No silence, truncated notes or duplicate beats at the join.
    pad = SR//8
    score = track(beat*4*bars+4)
    def play(at,degree,voice,beats,volume,pan):
        octave,step = divmod(degree,7)
        midi = key+12*octave+(0,2,4,5,7,9,11)[step]
        put(score,pad/SR+at*beat+rng.uniform(-.012,.012),note(midi,voice,round(beats*beat,2)),
            volume*rng.uniform(.92,1.05),pan)
    for bar in range(bars):
        at = 4*bar
        root = int(progression[bar%8])
        bottom = root if root<=3 else root-7
        play(at,bottom-14,"bass",3.9,.105,-.03)
        if day or bar%4==2:
            play(at+2.5,bottom-10,"bass",1.4,.062,.02)
        for i in (0,2,4):
            play(at,bottom+i-7,"strings",4.6,.024 if day else .039,(-.55,.24,.65)[i//2])
        steps = (0,4,7,9,4,2,7,4) if bar%2==0 else (0,4,9,7,2,4,7,9)
        for n,step in enumerate(steps):
            if (quiet and n in (3,5,7)) or n==7 and bar%4==3:
                continue
            play(at+n*.5+.031*(n%2),bottom-7+step,"keys" if quiet else "pluck",1.85,
                 .076 if n%2==0 else .045,-.39 if n%3 else .28)
        phrase = (verse,answer,verse,answer)[(bar//4)%4]
        if bar%4==3:
            play(at,root,"keys",3.5,.118,.2)
            if bar<bars-1:
                play(at+2.5,bottom+11,"glass",1.8,.04,.51)
            continue
        rhythm = ((0,.85),(1,.48),(1.5,1.3),(3,.68)) if day else ((.25,1.24),(1.75,.75),(2.5,1.32))
        for j,(offset,length) in enumerate(rhythm):
            if bar%4==2 and j==1:
                continue
            step = phrase[((bar%4)*3+j)%8]
            if j==0 and (step-root)%7 not in (0,2,4):
                step += 1 if (step-root)%7 in (1,3) else -1
            wind = not quiet and (bar//4+int(title[-1]))%2==1
            voice = "reed" if wind else "keys"
            play(at+offset,step,voice,length if wind else length+.54,.097 if wind else .157,.14)
            if j==0 and bar%2==0:
                play(at+offset+.018,step+7,"glass",2,.033,.42)
    for delay,vol in ((.16,.104),(.29,.077),(.43,.058),(.59,.036)):
        n = int(delay*SR)
        score[n:] += score[:-n,::-1]*vol
    loop = score[pad:pad+period].copy()
    tail = score[pad+period:]
    loop[:len(tail)] += tail
    loop[-pad:] += score[:pad]
    export("score_"+title+".ogg",loop,"Island score / "+title,loop=True)


def noise(t,n):
    a = rng.normal(size=len(t))
    return np.convolve(a,np.ones(n)/np.sqrt(n),"same")


def effects():
    s = track(2.1)
    for i,pitch in enumerate((74,81,85,90,88)):
        put(s,(0,.08,.18,.29,.56)[i],note(pitch,"glass",1.48),.24-i*.023,.18*i-.36)
    export("prize.ogg",s,"Pearl and treasure")
    for title in ("field_craft_231.wav","field_craft_232.wav","simmer.ogg","salvage.ogg",
                  "rustle.ogg","breeze.ogg","sandstep.ogg","leafstep.ogg","rockstep.ogg","splash.ogg"):
        loop = title in ("breeze.ogg","rustle.ogg")
        dur = 11 if loop else .31 if "step" in title else 1.67
        s = track(dur)
        t = np.arange(len(s))/SR
        if loop:
            for channel in range(2):
                air = noise(t,130 if title=="breeze.ogg" else 7)
                env = np.interp(t,np.arange(0,12,.21),rng.uniform(.13,.62,58))
                s[:,channel] = air*env*np.minimum(1,np.minimum(t,dur-t)*3)
        else:
            n = 3 if "step" in title else 28 if title=="simmer.ogg" else 15
            for i in range(n):
                start = rng.uniform(.01,dur*.55 if n==3 else dur*.8)
                length = rng.uniform(.03,.19)
                u = np.arange(int(length*SR))/SR
                src = noise(u,{"sandstep.ogg":19,"leafstep.ogg":7,"rockstep.ogg":55,
                               "splash.ogg":23,"salvage.ogg":31,"field_craft_232.wav":4}.get(title,3))
                if title in ("splash.ogg","field_craft_231.wav","salvage.ogg"):
                    src += .46*np.sin(math.tau*u*rng.uniform(240,860)*(1+u*2.6))
                put(s,start,src*np.sin(np.pi*u/length)**2,.16,rng.uniform(-.5,.5))
            if "step" in title or title=="salvage.ogg":
                put(s,.018,np.sin(math.tau*t*113)*np.exp(-25*t),.52)
            if title=="salvage.ogg":
                for i,m in enumerate((49,62,71)):
                    put(s,.53+i*.047,note(m,"pluck",.73),.26)
            if title=="simmer.ogg":
                put(s,0,noise(t,5)*np.sin(math.pi*t/dur),.068)
        export(title,s,title.split('.')[0],loop)
    s = track(1.43)
    for at,hz in ((.01,2130),(.194,2380),(.33,2040),(.79,1870),(.96,2160)):
        x = np.arange(round(.144*SR))/SR
        put(s,at,np.sin(math.tau*x*(hz+1290*x+125*np.sin(25*x)))*np.sin(math.pi*x/.144)**2,.33)
    export("birdcall.ogg",s,"Grove call")


if __name__=="__main__":
    import sys
    # Keep note timing identical whether re-rendering the score or all assets.
    if "--score-only" not in sys.argv:
        effects()
    rng = np.random.default_rng(72810)
    for name,params in PIECES.items():
        render(name,params)
    path = ROOT/"audio-manifest.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    names = {e["file"] for e in entries}
    catalog["assets"] = [e for e in catalog["assets"] if e["file"] not in names]+entries
    path.write_text(json.dumps(catalog,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
