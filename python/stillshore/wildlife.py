"""Pixel animation for the animals simulated by critters."""
from functools import lru_cache
import math
import pygame as pg
from .relief import ALPHA
from .actor import on_island
from .timing import catch_progress


@lru_cache(None)
def frame(animal,n):
    s = pg.Surface((17,13))
    s.fill(ALPHA)
    s.set_colorkey(ALPHA)
    if animal=="沙蟹":
        for side in (-1,1):
            for i in range(3):
                step = (i+n)%2
                pg.draw.line(s,'#7b4532',(8+side*2,6+i),(8+side*(6-step),6+i*2))
            pg.draw.circle(s,'#c45433',(8+side*6,4+n%2),2)
            s.set_at((8+side*6,3+n%2),'#ffc897')
        pg.draw.ellipse(s,'#aa3e27',(4,4,9,6))
        pg.draw.ellipse(s,'#f48a45',(5,4,7,4))
        for x in (6,10):
            s.set_at((x,4),'#332c21')
    elif animal=="粉蝶":
        for side in (-1,1):
            w = (1,3,5,3)[n]
            pg.draw.polygon(s,'#67413f',[(8,7),(8+side*w,1),(8+side*(w+1),7),(8+side*2,10)])
            pg.draw.polygon(s,'#ffdd86',[(8,7),(8+side*w,2),(8+side*w,6),(8+side*2,9)])
            s.set_at((8+side*w,3),'#fffedd')
        pg.draw.line(s,'#4d4732',(8,5),(8,9))
    else:
        for side in (-1,1):
            for k in (-1,1):
                pg.draw.line(s,'#bde9e0',(8,5),(8+side*(7-n%2),5+k*(n%3+1)))
        pg.draw.line(s,'#234049',(8,3),(8,11),2)
        pg.draw.line(s,'#4acdd4',(8,4),(8,10))
        pg.draw.circle(s,'#1f4858',(8,3),1)
    return s


def motion(name,x,y,seed,elapsed,player):
    phase = elapsed + seed*.45
    dx,dy = x-player[0],y-player[1]
    near = max(0.,1-math.hypot(dx,dy*1.65)/70)
    # A crab scuttles sideways. Flying insects lift away as the traveller nears.
    away = dx/math.hypot(dx,dy,6)
    if name=="沙蟹":
        stride = math.sin(phase*1.5)
        return (x+2*stride**3+2*near*away,y+math.sin(phase),
                int(phase*9)%4 if abs(stride)>.45 or near else 0)
    flap = 10 if name=="粉蝶" else 17
    return (x+math.sin(phase*1.75)*5+near*3*away,
            y-8+math.cos(phase*2.3)*3-6*near,int(phase*flap)%4)


def picture(animal,x,y,seed,elapsed,player,zoom,origin,state=None):
    u,v,n = motion(animal,x,y,seed,elapsed,player)
    if state:
        if animal=="沙蟹":
            n = int(elapsed*18)%4 if state.burst else 0
            u,v = x,y
        else:
            hover = 1. if animal=="蜻蜓" else 3.
            u = x+math.sin(elapsed*3+seed)*hover
            v = y-5-state.lift*(15 if animal=="蜻蜓" else 10)+math.cos(elapsed*5+seed)*hover
            if state.rest and state.lift<.1:
                n = 0 if animal=="粉蝶" else 2
    pic = pg.transform.scale_by(frame(animal,n),zoom)
    pos = round(origin[0]+u*zoom),round(origin[1]+v*zoom)
    return pic,pic.get_rect(center=pos)


def swing(g,job,actor,to_screen,zoom):
    """Draw a transparent pixel-art rim, mesh and shaft, anchored to the hand."""
    a = g.animals[job.target]
    crab = a.name=="沙蟹"
    u = catch_progress(job)
    reach = min(1.,u/.43,(1-u)/.46)
    from .activities import catch_pose, ORIGIN
    wrist = on_island(catch_pose(u,job.product).hand-ORIGIN)
    hand = pg.Vector2(actor.midbottom)
    target = pg.Vector2(to_screen(*g.world_position(*(job.aim or (a.x,a.y)))))
    target.y -= (2 if crab else 7)*zoom
    direction = -1 if target.x < hand.x else 1
    hand += pg.Vector2(wrist.x*direction,wrist.y)*zoom
    target = hand+(target-hand).clamp_magnitude(0,65*zoom) if target!=hand else hand
    start = hand+pg.Vector2(7*direction,-12)*zoom
    center = start.lerp(target,reach)
    center.y -= 9*zoom*math.sin(math.pi*reach)
    r = round(9*zoom)
    height = round((5 if crab else 8)*zoom)
    box = pg.Rect(0,0,2*r,2*height)
    box.center = center
    bounds = box.union(pg.Rect(hand,(1,1))).inflate(12,round(20*zoom))
    pic = pg.Surface(bounds.size,pg.SRCALPHA)
    box.move_ip(-bounds.left,-bounds.top)
    hand -= bounds.topleft
    edge = box.midleft if direction==1 else box.midright
    ink = "#493b2c"
    light = "#f6ca7a" if crab else "#c8f6e5"
    pg.draw.line(pic,ink,hand,edge,round(2*zoom)+1)
    pg.draw.line(pic,"#d79b59",hand,edge,round(zoom))
    tip = box.centerx-round(2*direction*zoom),box.bottom+round(4*zoom)
    for off in (-.9,-.45,0,.45,.9):
        point = box.centerx+round(r*off),box.centery
        pg.draw.line(pic,(247,245,204,170),point,tip,max(1,round(zoom*.65)))
    for n in (1,2):
        arc = box.inflate(-r*n//2,-height*n//2)
        arc.centery += round(n*height*.52)
        pg.draw.arc(pic,(236,240,203,170),arc,math.pi,math.tau)
    pg.draw.ellipse(pic,ink,box,round(zoom)+2)
    pg.draw.ellipse(pic,light,box.inflate(-2,-2),round(zoom))
    if job.hit:
        caught = pg.transform.scale_by(frame(a.name,int(u*8)%4),zoom*.67)
        pic.blit(caught,caught.get_rect(center=box.center))
    if u<.12 or u>.84:
        pic.set_alpha(round(255*max(0,min(1,u/.12,(1-u)/.16))))
    return pic,bounds.topleft
