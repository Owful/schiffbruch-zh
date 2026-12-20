"""A single timed pull shared by shaking, fishing and hand fishing."""
from . import ecology

WINDOWS = {"search":(0.,.43), "fish":(.18,.57), "scoop":(.02,.72)}
VERBS = {"search":"摇树", "fish":"提竿", "scoop":"合掌捞鱼"}


def active(g):
    j = g.job
    return (g.state=="play" and j is not None and j.name in WINDOWS and
            (j.name!="search" or g.tile(*j.target).obj in ecology.TREES))


def cursor(g):
    j = g.job
    start,end = WINDOWS[j.name]
    u = (j.elapsed/j.duration-start)/(end-start)
    n = (g.seed+g.day*23+j.target[0]*19+j.target[1]*31+j.variant*11)%23
    aim = .39+.32*n/22
    return u,aim


def tap(g):
    if not active(g):
        return False
    j = g.job
    u,aim = cursor(g)
    if j.attempted or u<0 or u>1:
        return True
    j.attempted = True
    j.stop = u
    gap = abs(u-aim)
    j.grade = 2 if gap<=.085 else 1 if gap<=.205 else 0
    if j.grade:
        g.audio_events.append("field_pluck.wav" if j.name=="search" else "field_gather_water_1.wav")
    return True


def draw(a):
    import pygame as pg
    g = a.game
    if not active(g):
        return
    j = g.job
    u,aim = cursor(g)
    if u>1.48:
        return
    box = pg.Rect(217,538,526,83)
    s = a.screen
    pg.draw.rect(s,"#10272b",box,border_radius=10)
    pg.draw.rect(s,"#5a827a",box,1,border_radius=10)
    if j.attempted or u>1:
        message = ("慢了一步" if not j.attempted else "偏了一点","稳稳接住","正中时机")[j.grade]
    elif u<0:
        message = "看好浮漂，等白线进入色带" if j.name=="fish" else "准备好"
    else:
        message = "白线进绿区时按下，金色正中最佳"
    a.text(message,236,548,14,(224,226,200))
    x,w,y = 236,345,594
    pg.draw.rect(s,"#304747",(x,y-6,w,12),border_radius=6)
    for size,c in ((.205,"#4baf91"),(.085,"#f2bd5e")):
        pg.draw.rect(s,c,(x+round(w*(aim-size)),y-6,round(2*size*w),12),border_radius=4)
    pos = x+round(w*(j.stop if j.attempted else min(1,max(0,u))))
    pg.draw.line(s,"#ffffff",(pos,y-10),(pos,y+10),3)
    pg.draw.polygon(s,"#fffbe0",[(pos-5,y-16),(pos+5,y-16),(pos,y-10)])
    a.button(VERBS[j.name]+"  空格",(598,556,130,47),lambda:tap(g),0<=u<=1 and not j.attempted,active=not j.attempted)
    a.buttons.append((box,lambda:tap(g),True))
