"""Stone hearth and animated flames. The stone ring has a fixed footprint."""
from functools import lru_cache
import math
import pygame as pg
from .relief import ALPHA

ROOT = (22,36)
STONES = [(-9,-3),(-5,-5),(0,-5),(5,-5),(9,-3),(10,0),
          (9,2),(5,4),(0,5),(-5,4),(-9,2),(-10,0)]


def ring(dst,stones,lit):
    for x,y in stones:
        u,v = ROOT[0]+x,ROOT[1]+y
        pg.draw.ellipse(dst,"#352732",(u-3,v-2,6,4))
        pg.draw.ellipse(dst,"#806365" if lit else "#65606a",(u-2,v-2,4,3))
        pg.draw.line(dst,"#ffb566" if lit else "#b9b7a0",(u-2,v-2),(u,v-2))
        if lit:
            dst.set_at((u-(1 if x>0 else -1),v-1),"#e5894c")


def tongue(dst,x,y,h,w,lean,curl,palette):
    # A broad base, a neck moving with the updraft and a free tip. Each
    # hotter layer follows the same centreline, tapering at its own height.
    for j,color in enumerate(palette):
        height = h*(1-.21*j)
        half = max(.6,w*(1-.20*j))
        pts = []
        for level,span in ((0,-.8),(.31,-1),(.60,-.54),(.81,-.26),(1.,0),
                           (.77,.21),(.55,.71),(.25,1),(0,.7)):
            shift = lean*level**1.7+curl*math.sin(level*math.pi*1.55)
            pts.append((round(x+span*half+shift),round(y-level*height)))
        pg.draw.polygon(dst,color,pts)


@lru_cache(maxsize=512)
def frame(stage,n,weather=0,boost=0):
    s = pg.Surface((45,46))
    s.fill(ALPHA)
    s.set_colorkey(ALPHA)
    x,y = ROOT
    phase = n*math.tau/24
    lit = stage>0
    pg.draw.ellipse(s,"#49402f",(x-12,y-5,25,12))
    pg.draw.ellipse(s,"#322533",(x-10,y-5,21,10))
    ring(s,STONES[:6],lit)
    if lit:
        pg.draw.ellipse(s,"#ae3725",(x-8,y-4,17,8))
        for i in range(15):
            px,py = x-7+i*11%15,y-2+i*7%5
            s.set_at((px,py),("#ff7628","#ffbc40","#ff4617")[(i+n//3)%3])
    for sign in (1,-1):
        a,b = (x+sign*6,y+2),(x-sign*5,y-3)
        pg.draw.line(s,"#281f24",a,b,5)
        pg.draw.line(s,"#87482d",a,b,3)
        pg.draw.line(s,"#c87d3f",a,b)
        pg.draw.ellipse(s,"#402533",(a[0]-2,a[1]-2,5,5))
        pg.draw.ellipse(s,"#e59851" if lit else "#bf8249",(a[0]-1,a[1]-1,3,3))
    if lit:
        wind = (1.4,3.4,5.3)[weather]+math.sin(phase)*1.8
        height = (4+stage*2.92+boost*1.5)*exposure(weather)
        for i,offset in enumerate((-3.5,3.5,0)):
            wave = phase*2+i*2.4
            h = height*(.62 if i!=2 else 1)*(.94+.115*math.sin(wave)+.07*math.sin(3*wave))
            w = (1.4+.52*stage)*(1.2 if i==2 else .87)*exposure(weather)**.55
            tongue(s,x+offset,y+1,h,w,wind+math.sin(wave)*2,math.cos(wave)*1.65,
                   ("#b63324","#f95a19","#ffaa23","#fff393"))
        tongue(s,x,y+1,(3+stage*1.28)*exposure(weather),2+.25*stage,wind*.31,math.sin(phase*4),
               ("#ffb526","#ffe05a","#fff4ba"))
        for j in range(2+stage+boost):
            u = (n/24*(1+j%2)+j*.381)%1.
            px = round(x+(j*7%11-5)+math.sin(phase+j)*1.8+wind*u)
            py = round(y-4-(height+9)*u)
            if 0<py<y and u<.87:
                pg.draw.line(s,("#fff1a1","#ffbd38","#e97535")[int(u*3)],
                             (px,py),(px,py+int(u<.52)))
    ring(s,STONES[6:],lit)
    return s


@lru_cache(maxsize=32)
def glow(stage,pulse):
    s = pg.Surface((55,31),pg.SRCALPHA)
    for i in range(13):
        alpha = round((i/12)**1.8*(15+stage*14+pulse*3))
        pg.draw.ellipse(s,(255,142,35,alpha),(i*2,i,55-i*4,31-i*2))
    return s


def exposure(weather):
    return (1.,.71,.49)[weather]


@lru_cache(96)
def halo(stage,pulse,weather):
    return pg.transform.scale_by(glow(stage,pulse),exposure(weather))


def fire(t,clock,weather,job=None,signal=False):
    from . import fuel
    stage = fuel.stage(t) if t.obj==35 else 0
    tick = int(clock*15+t.fire_id*7)%24
    boost = 0
    if job:
        u = job.elapsed/job.duration
        if job.name=="light" and u>.48:
            stage = min(5,1+int((u-.48)*11))
        elif job.name=="feed" and stage:
            boost = max(0,round(3*math.sin(math.pi*min(1.,max(0.,u-.49)/.51))))
    art = frame(stage,tick,weather,boost)
    if stage:
        smoke = fuel.profile(t.blend).smoke
        layer = pg.Surface(art.get_size(),pg.SRCALPHA)
        layer.blit(art,(0,0))
        haze = pg.Surface(art.get_size(),pg.SRCALPHA)
        for i in range(1+round(smoke*4)):
            u = (clock*.54+i*.39)%1
            x = 22+round(math.sin(clock*1.9+i)*2+(4+weather*6)*u)
            y = 23-round(20*u)
            pg.draw.circle(haze,(205,193,168,round(73*smoke*(1-u))),(x,y),round(1+u*4))
        if signal:
            for i in range(10):
                u = (i/10+clock*.42)%1
                x = 22+round(2*math.sin(clock*3-u*8)+(8+weather*3)*u)
                pg.draw.circle(haze,(250,245,219,round(196*(1-u*u))),(x,round(24-25*u)),round(2+u*5))
        layer.blit(haze,(0,0))
        art = layer
    return art,halo(stage,tick//4,weather) if stage else None
