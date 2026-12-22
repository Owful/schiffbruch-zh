"""Small wooden coaster projected along the same sea ray as the map."""
from functools import lru_cache
import math
import pygame as pg

PIVOT = (36,46)
WAKE = ("#72c9c1","#d4f3db","#55aeba")
INK, WOOD, HONEY, RIM = "#492730","#914128","#cf7838","#ffd284"


@lru_cache(256)
def frame(heading, tick, sink=-1, moving=True):
    # The bow is +u. v is across the deck, z always points up the mast.
    sx,sy = heading
    s = pg.Surface((73,69),pg.SRCALPHA)
    phase = tick*math.tau/16
    down = max(0,sink)/23
    bob = .6*math.sin(phase)
    def at(u,v=0,z=0):
        return round(36+sx*(u-sy*v)),round(46+(sy*u+v)/2-z)
    def line(color,a,b):
        pg.draw.line(s,color,at(*a),at(*b))
    def poly(color,points):
        pg.draw.polygon(s,color,[at(*p) for p in points])
    if moving or sink>=0:
        for i in range(24):
            t = (i/24+tick/16)%1
            u = -15-12*t if sink<0 else (i*13%37-18)*(1+.4*down)
            v = (1 if i%2 else -1)*(3+7*t)
            line(WAKE[i%3],(u,v),(u+1+i%3,v))
    if down>=.94:
        return s
    def level(u):
        return bob+1-14*down-(u/18)*min(5,down*11)
    def deck(u,v=0,z=0):
        return u,v,z+level(u)
    # Draw courses of planking down to the water, rear cabin and tiller.
    hull=[(-18,-4),(-13,-6),(7,-6),(15,-3),(21,0),(15,3),(7,6),(-13,6),(-18,4)]
    def planks(shape,lo,colors):
        for i,col in enumerate(colors):
            row = [deck(u,v,lo+i) for u,v in shape if level(u)+lo+i>=0]
            if len(row)>=3:
                poly(col,row)
    planks(hull,0,[INK,"#6e362a",WOOD,HONEY,INK,RIM,"#bd6530"])
    planks([(-16,-3),(6,-4),(18,0),(6,4),(-16,3)],7,["#f6bb6c"])
    if level(-12)+7>0:
        planks([(-18,-4),(-8,-4),(-8,4),(-18,4)],7,[INK,WOOD,HONEY,WOOD,INK,"#b74425","#e57839"])
        for v in (0,3):
            line("#442c2a",deck(-13,v,8),deck(-11,v,10))
        if sy<0:
            for v in (-2,1):
                line("#ffdb79",deck(-18,v,9),deck(-18,v+1,9))
    if level(20)+8>0:
        line(INK,deck(14,0,6),deck(25,0,10))
        line(RIM,deck(15,0,7),deck(25,0,11))
    # Rigging and a bowed linen sail. Fold forward after the impact.
    fall = max(0.,(down-.13)/.87)
    def rig(z,v=0,curve=0):
        return deck(-1+z*fall*.68+curve,v,z*(1-.73*fall))
    if rig(32)[2]>0:
        for u in (-17,22):
            line("#64412f",rig(28),deck(u,0,max(8,-level(u))))
        line(INK,rig(6),rig(34))
        line(RIM,rig(7,0,1),rig(33,0,1))
        flag = rig(34)
        poly("#d43823",[flag,rig(30),(flag[0]-10,0,flag[2]-2+math.sin(phase))])
        line("#ff8c50",flag,(flag[0]-6,0,flag[2]-1))
        line(WOOD,rig(29,-11),rig(29,11))
        for i in range(19):
            def seam(v,h):
                return rig(28-h,v,(3.6+math.sin(phase)*.5)*math.sin(math.pi*h/19))
            pts = [seam(v,h) for v,h in ((-10,i),(10,i),(10,i+1),(-10,i+1))]
            if min(p[2] for p in pts)<0:
                break
            poly(("#fff7d5","#fff1c9","#f6ddb0","#edc796","#c9976e")[min(4,i//4)],pts)
            line("#ae7654",pts[1],pts[2])
            if i in (1,15):
                line("#da633b",pts[0],pts[1])
        if sy<0:
            line("#865333",rig(7),rig(29))
    for i in range(18):
        u = -17+2*i
        if sink<0 and not moving:
            continue
        v = min(6,(21-u)*.45)+1
        line("#d8f9df" if (i+tick)%5<2 else "#5cc3be",(u,v),(u+1,v))
        if sink>=0:
            h = math.sin(down*math.pi)*(2+7*math.sin(i*2.7+phase))
            if h>0:
                line("#b7eeed",(u,v,h),(u+1,v,h+1))
    return s


def draw(a,position,heading,clock,sinking=False,moving=True):
    stage = min(23,max(0,int((clock-3)*12))) if sinking else -1
    art = frame(heading,int(clock*12)%16,stage,moving)
    picture = pg.transform.scale_by(art,a.zoom)
    if stage>=20:
        picture.set_alpha(round(255*max(0,min(1,(5-clock)/.33))))
    x,y = a.to_screen(*position)
    a.screen.blit(picture,(round(x-PIVOT[0]*a.zoom),round(y-PIVOT[1]*a.zoom)))


@lru_cache(192)
def launch(heading,turn,tick,moving):
    """The small steam launch in the log, with a lit wheelhouse behind the bow."""
    sx,sy = heading
    angle = math.pi*turn/24
    c,d = math.cos(angle),math.sin(angle)
    phase = tick*math.tau/16
    bob = round(.65*math.sin(phase))
    s = pg.Surface((83,75),pg.SRCALPHA)
    def at(u,v=0,z=0):
        u,v = c*u-d*v,d*u+c*v
        return 41+round(sx*(u-sy*v)),52+bob+round((sy*u+v)/2-z)
    def stroke(col,a,b,width=1):
        pg.draw.line(s,col,at(*a),at(*b),width)
    def row(points,z,col):
        pg.draw.polygon(s,col,[at(u,v,z) for u,v in points])
    if moving:
        for i in range(29):
            t = (i/29+tick/16)%1
            u,v = -18-12*t,(-1)**i*(4+6*t)
            stroke(WAKE[i%3],(u,v,0),(u+2,v,0))
    hull = ((-20,-5),(-17,-7),(10,-7),(18,-4),(24,0),(18,4),(10,7),(-17,7),(-20,5))
    for z,col in enumerate(("#8dd4c5","#77382c","#af5436","#152333","#1f3940","#274955","#122735","#eda454")):
        row(hull,z,col)
    row([(u*.91,v*.8) for u,v in hull],7,"#92654a")
    def box(x,w,b,h,palette):
        sides = ((x-w,-b),(x+w,-b),(x+w,b),(x-w,b))
        for z in range(h):
            row(sides,8+z,palette[z%len(palette)])
    def cabin():
        box(1,7,5,8,("#3b2928","#5d4538","#d09862","#2b3841","#2b3841","#2b3841","#e2aa64","#443432"))
        for v in (-5,5):
            for u in (-4,0,4):
                stroke("#ffe7a1",(u,v,12),(u+2,v,12),2)
        for u in (-6,8):
            stroke("#ffecb0",(u,-2,12),(u,2,12),2)
        row(((-7,-6),(9,-6),(9,6),(-7,6)),16,"#172b34")
        row(((-6,-5),(8,-5),(8,5),(-6,5)),16,"#49717a")
    def funnel():
        box(-11,2.5,2.5,14,("#1b2533",)*9+("#cd6236",)*3+("#151f2a",)*2)
    def lamp():
        stroke("#302c31",(13,0,8),(13,0,26),2)
        stroke("#e0a45d",(13,0,8),(13,0,26))
        x,y = at(13,0,26)
        pg.draw.circle(s,"#f9a950",(x,y),3)
        pg.draw.rect(s,"#fffee0",(x-1,y-2,3,4))
        if tick in (0,1,2,8,9):
            pg.draw.line(s,"#fff8b3",(x-5,y),(x+5,y))
    for feature in sorted((funnel,cabin,lamp),key=lambda fn:at({funnel:-11,cabin:1,lamp:13}[fn])[1]):
        feature()
    for i in range(8):
        t = (tick/16+i/8)%1
        x,y = at(-11-t*(10 if moving else 3),1.8*math.sin(phase+i),23+t*12)
        pg.draw.circle(s,(145,155,152,round(190*(1-t))),(x,y),round(1+3*t))
    return s


def draw_launch(a):
    g,r = a.game,a.game.rescue
    heading = tuple(1 if b>=a0 else -1 for a0,b in zip(r["outer"],r["dock"]))
    depart = g.state=="rescue_depart"
    u = min(1.,max(0.,r.get("turn",1.) if depart else 0.))
    turn = round(24*u*u*(3-2*u))
    moving = g.state=="rescue_approach" or (depart and u>=1)
    pic = launch(heading,turn,int(a.elapsed*12)%16,moving)
    x,y = a.to_screen(*r["ship"])
    a.screen.blit(pg.transform.scale_by(pic,a.zoom),(round(x-41*a.zoom),round(y-52*a.zoom)))
