"""Timed actions share a control but vary their rhythm and precision."""
from . import ecology, shake, handfish

WINDOWS = {"chop":(.08,.47), "search":(0.,.43), "fish":(.18,.57), "scoop":(.02,.72)}
VERBS = {"chop":"落斧", "search":"摇树", "fish":"提竿", "scoop":"合掌捞鱼"}


def difficulty(g,j):
    t = g.tile(*j.target)
    if j.name=="fish":
        sea = t.art==1 or any(g.tile(*p).art==1 for p in g.neighbors(*j.target))
        return (2+int(bool(g.weather))) if sea else 0
    if j.name=="scoop":
        return 3 if g.swimming==1 else 1
    if j.name=="chop":
        from . import botany
        return 3 if t.obj==34 else 2 if botany.stage(g,j.target) in (2,3) else 1
    return 1 if t.obj==34 else 0


def zones(j):
    return ((.23,.095),(.192,.08),(.161,.067),(.133,.053))[j.level]


def bonus(g,j,rare):
    if not j.grade:
        return 0
    if g.rng.random()<(.025,.065,.14,.24)[j.level]*j.grade:
        g.gain(rare,1)
    return min(j.level,(j.level+j.grade)//2) if j.name=='fish' else max(0,j.level-1)


def logs(g,j):
    from . import botany, forage as f
    dry = botany.stage(g,j.target)==4
    wood,twig = (f.DEADWOOD,f.DRY) if dry else (144,143)
    count = 2 + (j.level+1)*j.grade//2
    items = (wood,)*count+(twig,)
    if j.grade and g.rng.random()<(.045,.09,.16,.28)[j.level]*j.grade:
        items += (f.HARDWOOD,)
    return items


def active(g):
    j = g.job
    return (g.state=="play" and j is not None and j.name in WINDOWS and j.beats!=[] and
            (j.name!="search" or g.tile(*j.target).obj in ecology.TREES))


def cursor(g):
    j = g.job
    start,end = WINDOWS[j.name]
    u = (j.elapsed/j.duration-start)/(end-start)
    n = (g.seed+g.day*23+j.target[0]*19+j.target[1]*31+j.variant*11)%23
    aim = .39+.32*n/22
    # Keep the first cue predictable, accelerate the sweep on difficult targets.
    return aim+(u-aim)*(1.,1.12,1.31,1.53)[j.level],aim


def tap(g):
    if not active(g):
        return False
    j = g.job
    if j.beats is not None:
        shake.tap(g,j)
        return True
    if handfish.active(j):
        handfish.tap(g,j)
        return True
    if j.duel:
        g.pulling = True
        return True
    u,aim = cursor(g)
    if j.attempted or u<0 or u>1:
        return True
    j.attempted = True
    j.stop = u
    gap = abs(u-aim)
    good,perfect = zones(j)
    j.grade = 2 if gap<=perfect else 1 if gap<=good else 0
    # A precise tap already has its own visual feedback. Leave the actual
    # stroke to the animation, without a dry twig click over the axe.
    if j.grade and j.name not in ("search","chop"):
        g.audio_events.append('field_gather_water_1.wav')
    return True


def draw(a):
    import pygame as pg
    g = a.game
    if not active(g):
        return
    j = g.job
    if j.beats is not None or j.duel:
        from . import fieldwork
        return fieldwork.draw(a)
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
    message = ('轻松','普通','困难','险峻')[j.level]+'  ·  '+message
    a.text(message,236,548,14,(224,226,200))
    x,w,y = 236,345,594
    pg.draw.rect(s,"#304747",(x,y-6,w,12),border_radius=6)
    for size,c in zip(zones(j),('#4baf91','#f2bd5e')):
        pg.draw.rect(s,c,(x+round(w*(aim-size)),y-6,round(2*size*w),12),border_radius=4)
    pos = x+round(w*(j.stop if j.attempted else min(1,max(0,u))))
    pg.draw.line(s,"#ffffff",(pos,y-10),(pos,y+10),3)
    pg.draw.polygon(s,"#fffbe0",[(pos-5,y-16),(pos+5,y-16),(pos,y-10)])
    a.button(VERBS[j.name]+"  空格",(598,556,130,47),lambda:tap(g),0<=u<=1 and not j.attempted,active=not j.attempted)
    a.buttons.append((box,lambda:tap(g),True))
