"""Tiny colour-keyed objects shared by the map, backpack and recipe list."""
from functools import lru_cache
from io import BytesIO
import math
import wave
from array import array
import pygame as pg

from . import forage as f
from .relief import ALPHA


@lru_cache(None)
def icon(item):
    dst = pg.Surface((19,17))
    dst.fill(ALPHA)
    dst.set_colorkey(ALPHA)
    def line(a,b,c,w=1):
        pg.draw.line(dst,c,a,b,w)
    def poly(points,c):
        pg.draw.polygon(dst,c,points)
    def oval(x,y,w,h,c):
        pg.draw.ellipse(dst,c,(x,y,w,h))
    ink,cream,gold,wood = '#303e38','#fff1c2','#f4bc59','#a6683d'
    if item in (f.DRY,f.DEADWOOD,f.HARDWOOD):
        width = 2 if item==f.DRY else 6
        line((3,13),(14,4),ink,width+2)
        line((3,13),(14,4),gold if item==f.HARDWOOD else "#ad8462",width)
        line((4,12),(13,5),cream)
        if item==f.DRY:
            line((9,8),(7,3),wood,2)
    elif item==f.PEARL:
        oval(2,2,15,15,"#4e597b")
        oval(3,2,13,13,"#adcddf")
        oval(4,3,10,10,"#ffede7")
        oval(5,4,5,4,"white")
    elif item in (f.SALT,f.BRINE):
        poly([(2,6),(17,6),(14,15),(6,15)],ink)
        oval(2,3,15,7,"#b4dace")
        oval(4,4,11,5,"#278caf" if item==f.BRINE else "white")
    elif item in (f.FRUIT,f.COCONUT):
        coconut = item==f.COCONUT
        oval(3,4,13,13,"#482f29")
        oval(4,4,11,11,"#ae6231" if coconut else "#d33d39")
        oval(5,5,7,6,"#e79943" if coconut else "#ff8345")
        line((6,7),(8,6),cream)
        if coconut:
            for x,y in ((11,6),(9,9),(12,10)):
                oval(x,y,2,2,ink)
        else:
            line((9,6),(10,2),wood,2)
            oval(10,1,6,3,"#a2d34b")
    elif item==f.TORCH:
        line((5,16),(11,6),wood,3)
        poly([(7,8),(9,3),(11,1),(14,4),(15,9),(11,11)],'#ed662b')
        oval(9,5,5,5,'#ffdf62')
    elif item in (f.FISH,f.GRILLED,f.CURED,f.SILVER):
        poly([(1,5),(6,8),(1,13)],"#66cbbd")
        oval(4,3,14,11,ink)
        oval(5,4,12,9,'#cd763a' if item in (f.GRILLED,f.CURED) else '#b2c3ff' if item==f.SILVER else '#419fba')
        oval(6,8,11,4,'#ffc66b' if item==f.GRILLED else '#c3f3da')
        oval(13,5,3,3,ink)
        dst.set_at((13,5),cream)
    elif item in (f.MOON,f.LANTERN):
        if item==f.LANTERN:
            pg.draw.circle(dst,wood,(9,5),4,2)
            oval(2,4,15,13,"#28363d")
            oval(4,5,11,10,"#287587")
            for y in (5,14):
                line((3,y),(15,y),gold,2)
        else:
            line((9,7),(9,15),ink,3)
            line((9,7),(9,15),"#5cbe8f")
            for x in (3,15):
                line((9,14),(x,10),"#1d554f",3)
                line((9,13),(x,9),"#7ccc88")
        py = 9 if item==f.LANTERN else 6
        for dx,dy in [(0,-3),(-3,-1),(3,-1),(-2,2),(2,2)]:
            oval(7+dx,py+dy-2,5,5,"#21839c")
            oval(8+dx,py+dy-1,3,3,"#7bf5ee")
        oval(7,py-2,5,5,"#d9fff3")
        dst.set_at((9,py),cream)
    elif item==f.WOODPILE:
        line((1,12),(14,5),ink,2)
        line((4,11),(3,7),wood)
        line((1,12),(14,5),gold)
        for x,y in ((3,12),(8,13),(6,9)):
            end = (x+7,y-3)
            line((x,y),end,'#47292a',6)
            line((x,y),end,'#89452f',4)
            line((x,y-1),(end[0],end[1]-1),'#dd8c44')
            oval(x-2,y-2,5,5,'#522c25')
            oval(x-1,y-1,3,3,'#ffda86')
            dst.set_at((x,y),'#b96832')
    elif item in (f.CRAB_NET,f.BUG_NET):
        line((2,15),(10,8),ink,3)
        line((2,14),(10,7),wood,2)
        color = '#d5ebdb' if item==f.BUG_NET else '#edbf7d'
        poly([(5,6),(13,2),(17,8),(12,14)],'#447670')
        for x in (7,10,13):
            line((x,6),(x+2,11),color)
        pg.draw.ellipse(dst,ink,(4,1,14,10),2)
        pg.draw.ellipse(dst,color,(5,1,12,9),1)
    elif item in (f.CRAB,f.ROAST):
        from .wildlife import frame
        if item==f.ROAST:
            oval(1,7,18,10,'#56894b')
        dst.blit(frame("沙蟹",0),(1,2))
        if item==f.ROAST:
            for x in (7,11):
                line((x,1),(x-1,5),cream)
    elif item in (f.SHELL,f.MARK):
        off = -4 if item==f.MARK else 0
        if off:
            line((9,6),(9,16),ink,3)
            line((9,6),(9,15),gold)
        poly([(3,8+off),(6,5+off),(12,5+off),(16,8+off),(11,14+off),(8,14+off)],'#7d4a43')
        for j in range(-5,6,2):
            line((9,12+off),(9+j,5+off+abs(j)//2),'#f2a47d',2)
            line((9,10+off),(9+j,5+off+abs(j)//2),cream)
    elif item in (f.DRIFT,143,f.KINDLING):
        for j in ((-2,1,4) if item==f.KINDLING else (1,)):
            a,b = (2,11+j),(15,5+j)
            line(a,b,'#5c3f31',4)
            line((5,10+j),(5,6+j),wood,2)
            line(a,b,'#cc8348' if item!=f.DRIFT else '#dcae78',2)
            line((3,10+j),(14,5+j),cream)
        if item==f.KINDLING:
            line((7,6),(10,13),ink,3)
            line((7,6),(10,13),gold)
    elif item in (f.HERB,147,f.REED,149):
        for j in (-5,-2,2,5):
            pt=(9+j,2+abs(j)//2)
            line((9,15),pt,ink,2)
            line((9,14),pt,'#afcf69')
            if item==f.REED:
                line(pt,(9+j,pt[1]+4),wood,3)
                line(pt,(9+j,pt[1]+2),gold)
            else:
                oval(pt[0]-2,pt[1]+2,5,5,'#287558')
                line((pt[0]-2,pt[1]+4),(pt[0],pt[1]+2),'#bced70')
                if item==f.HERB:
                    oval(pt[0]-2,pt[1]-1,4,4,'#b89aff')
                    dst.set_at(pt,cream)
        if item==149:
            pg.draw.ellipse(dst,'#5a442b',(2,4,15,10),3)
            pg.draw.ellipse(dst,'#eed47c',(2,4,15,10),1)
    elif item in (f.RESIN,f.FLINT,145,f.STRIKER):
        c = ('#984934','#df8639','#ffc659') if item==f.RESIN else ('#384554','#637692','#a4b7c2')
        if item==145:
            c = ('#635e54','#999481','#d5c3a2')
        poly([(2,13),(4,8),(10,3),(14,5),(17,12),(12,15),(5,15)],c[0])
        poly([(3,12),(6,7),(10,4),(14,7),(12,12),(6,13)],c[1])
        poly([(4,11),(6,7),(10,4),(10,9)],c[2])
        line((6,8),(9,5),cream)
        if item==f.STRIKER:
            for x,y in [(13,1),(17,3),(15,9)]:
                line((12,6),(x,y),gold)
    elif item in (f.CAP,f.RATION):
        if item==f.RATION:
            oval(1,7,17,9,'#22654a')
            poly([(2,6),(10,12),(17,5),(13,14),(5,14)],'#88a444')
        for x,y in ((7,7),(13,10)):
            line((x,y),(x-1,14),ink,4)
            line((x,y),(x-1,13),cream,2)
            oval(x-5,y-4,10,7,'#813d2a')
            oval(x-4,y-4,8,5,'#ea7837')
            line((x-3,y-2),(x,y-3),cream)
    elif item in (f.BALM,f.BOTTLE):
        w = 4 if item==f.BOTTLE else 7
        oval(9-w,5,2*w+1,11,ink)
        oval(10-w,5,2*w-1,9,'#32adbb' if item==f.BOTTLE else '#8277b0')
        pg.draw.rect(dst,cream,(8,8,4,4))
        line((7,3),(11,3),'#62c9cb',3)
        line((7,1),(11,1),wood,2)
        line((10-w,7),(10-w,11),'#dbffff')
    elif item in (f.MAT,f.TAG,f.BASKET):
        if item==f.BASKET:
            pg.draw.ellipse(dst,ink,(4,1,11,11),2)
        pg.draw.rect(dst,ink,(2,6,15,9),border_radius=2)
        pg.draw.rect(dst,wood,(3,6,13,8))
        for j in range(3,16,3):
            line((j,6),(j,12),gold,2)
        line((2,7),(16,7),cream)
        if item==f.TAG:
            for j in (6,9,12):
                line((j,9),(j-1,11),ink)
        if item==f.MAT:
            line((7,5),(7,14),ink,2)
    else:
        line((9,1),(9,14),ink,2)
        oval(4,4,11,10,'#9e5f27')
        oval(5,4,8,9,gold)
        line((6,6),(6,9),cream)
        line((3,12),(15,12),cream)
        if item==f.CHIME:
            line((2,2),(16,2),wood,2)
            for x in (2,16):
                line((x,3),(x,15),cream)
    return dst


def draw_icon(s,item,x,y,zoom=1.25):
    pic = pg.transform.scale_by(icon(item),zoom)
    s.blit(pic,pic.get_rect(center=(x,y)))


def crickets():
    """Two distant insects answering each other. Both rest at the loop seam."""
    rate = 22050
    samples = array("h",[0]) * (rate*12)
    for caller,times in enumerate(((.15,.62,1.27,3.74,4.18,6.3,6.83,9.44,10.06,10.6),
                                   (1.48,2.38,3.28,5.4,6.15,8.16,9.23,11.42))):
        for j,start in enumerate(times):
            for k in range(3+(j+caller)%3):
                offset = round((start+k*(.043+.014*caller))*rate)
                length = round((.029+.01*caller)*rate)
                pitch = 3080-620*caller+45*math.sin(j)+12*k
                for i in range(length):
                    t = i/rate
                    envelope = math.sin(math.pi*i/length)**2
                    phase = math.tau*t*(pitch-42*i/length)
                    samples[offset+i] += round((5700-2700*caller)*envelope*math.sin(phase))
    buf = BytesIO()
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,rate,0,"NONE","NONE"))
        w.writeframes(samples.tobytes())
    buf.seek(0)
    return buf


def lantern(long):
    """A pair of distant whistle notes, with breath at both ends."""
    buf = BytesIO()
    rate = 22050
    samples = array("h")
    length,pitch = (.77,392) if long else (.26,587.33)
    for i in range(int(rate*(length+.16))):
        t = i/rate
        phase = math.tau*pitch*t+.06*math.sin(math.tau*4*t)
        fade = min(1,t/.035)*min(1,max(0,(length+.16-t)/.22))**2
        tone = math.sin(phase)+.16*math.sin(2*phase)+.06*math.sin(3.01*phase)
        samples.append(round(6700*fade*tone))
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,rate,0,"NONE","NONE"))
        w.writeframes(samples.tobytes())
    buf.seek(0)
    return buf


def chime():
    """A small three-note bell made from decaying, slightly detuned partials."""
    buf = BytesIO()
    rate = 22050
    samples = array("h",[0]) * (rate*2)
    for start,pitch in ((.02,740),(.39,988),(.96,880)):
        offset = int(start*rate)
        for i in range(rate):
            t = i/rate
            phase = math.tau*pitch*t
            sound = (math.sin(phase)+.32*math.sin(phase*2.03)+.13*math.sin(phase*3.81))
            samples[i+offset] += int(6500*sound*min(1,t*200)*math.exp(-5*t))
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,rate,0,"NONE","NONE"))
        w.writeframes(samples.tobytes())
    buf.seek(0)
    return buf


@lru_cache(None)
def pick_mask(item):
    s = pg.Surface((23,23))
    s.fill(ALPHA)
    s.set_colorkey(ALPHA)
    s.blit(icon(item),(2,4))
    return s


def ground(item,phase):
    # Rare, brief glints on ordinary finds. Keep story clues easy to spot.
    return glowing(item,min(3,int(phase*5)%28))


@lru_cache(maxsize=192)
def glowing(item,frame):
    s = pg.Surface((23,23))
    s.fill(ALPHA)
    s.set_colorkey(ALPHA)
    pg.draw.ellipse(s,'#586043',(4,17,16,4))
    s.blit(icon(item),(2,4))
    if frame<=2 or item in f.STORY:
        k = (1,2,3,1)[frame%4]
        for x,y in ([(16,4),(4,9)] if item in f.STORY else [(16,4)]):
            pg.draw.line(s,'#fff3a1',(x-k,y),(x+k,y))
            pg.draw.line(s,'#ffffea',(x,y-k),(x,y+k))
    return s
