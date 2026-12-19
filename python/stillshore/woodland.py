"""Environmental animation at native pixel resolution. Origin at trunk base."""
import math
import pygame as pg

from . import flora, habitats, keepsakes, forage, scenery, timing
from .actor import V, xy, ease, pulse
from .model import TIMBER


def leaf(s,p,name,n):
    x,y = xy(p)
    palette = flora.LEAVES.get(name,flora.BARK)
    if name=="枯木":
        pg.draw.line(s,flora.BARK[1],(x-1,y-1),(x+1,y),2)
        s.set_at((x,y-1),flora.BARK[3])
    elif name in ("山松","水杉","风剪松"):
        for k in (-1,1):
            pg.draw.line(s,palette[1],(x,y),(x+k,y-3))
        pg.draw.line(s,palette[4],(x,y),(x+2,y-2))
    else:
        d = 1 if n%2 else -1
        pg.draw.line(s,palette[0],(x-d,y+1),(x+d,y),2)
        pg.draw.line(s,palette[4],(x-d,y),(x+d,y-1))


def litter(s,root,name,t,side,count,span):
    for j in range(count):
        u = (t-.056*(j%5))/(.48+.046*(j%4))
        if not 0<=u<1.36:
            continue
        end = min(1.,u)
        x = side*((j*11%17-8)*.58 + end*span*((j*5)%9)/8)
        x += 2.45*math.sin(j*2+end*8)
        y = -(1-end)*(14+3*(j%4))+1-(j%3)
        leaf(s,root+V(x,y),name,j+int(u*6))


def tilted(s,top,pivot,angle,dy=0):
    # Rotate only the severed trunk and its crown. The lower cut never moves.
    centre = V(top.get_width()/2,top.get_height()/2)
    offset = centre-V(20.5,top.get_height())
    image = pg.transform.rotate(top,-angle)
    anchor = pivot+offset.rotate(angle)+V(0,dy)
    s.blit(image,image.get_rect(center=xy(anchor)))


def rustle(s,base,root,name,u,side,variant):
    pull = pulse(u,.216,.297,.318,.406)
    release = max(0,u-.317)
    bend = (-2.1*pull+1.9*math.sin(release*52)*math.exp(-release*11))*side
    if variant>=2:
        bend = 0.
        for beat in (.244,.32):
            dt = max(0.,u-beat)
            bend += side*3.1*math.sin(dt*77)*math.exp(-dt*16)
    # Short strips flex progressively from root to crown, never moving the feet.
    for y in range(0,base.get_height(),2):
        shift = round(bend*min(1.,max(0.,(base.get_height()-y-6)/20)))
        s.blit(base,(root.x-base.get_width()//2+shift,root.y-base.get_height()+2+y),
               (0,y,base.get_width(),2))
    if variant<2 and .06<u<.76:
        # A hanging twig follows the fingers before springing back.
        a = root+V(0,-15)
        tip = a+V(-side*(1.6+pull),2.6-(variant%2)+3*pull)*pulse(u,.06,.16,.46,.54)
        pg.draw.line(s,flora.BARK[1],xy(a),xy(tip),2)
        leaf(s,tip,name,variant)
    litter(s,root,name,(u-.307)*3,-side,7+variant%2,11)
    litter(s,root,name,(u-.345)*3,side,4,9)
    if .317<u<.68:
        # The same forked twig then travels up in the player's hand.
        drop = min(1.,(u-.317)/.216)
        bounce = math.sin(min(1.,max(0.,u-.533)/.076)*math.pi)
        pos = root+V(-side*(2+2*drop),-12+12*drop**2-1.9*bounce)
        axis = V(2*side,-1).rotate((drop-1)*side*132)
        pg.draw.line(s,"#613820",xy(pos-axis),xy(pos+axis),2)
        pg.draw.line(s,"#ffc176",xy(pos-axis),xy(pos+axis))
        pg.draw.line(s,"#df994b",xy(pos),xy(pos+V(-side,-2)))


def performance(g,job,clock,assets):
    x,y = job.target
    obj = g.tile(x,y).obj
    if obj not in (*TIMBER,34):
        obj = job.product if job.product in TIMBER else TIMBER[0]
    n = scenery.variation(g.seed,x,y)
    name = habitats.tree_name(g,x,y,obj) if obj in TIMBER else "榕树"
    frame = int(clock*2+n*.37)%4
    if obj==34:
        tree = assets.sprite(34,0)
    else:
        tree = flora.tree(name,n%6,frame if job.name=="search" else 0)
    side = 1 if g.world_position(*g.tree_root(x,y))[0]>=g.world_position()[0] else -1
    s = pg.Surface((117,105),pg.SRCALPHA)
    root = V(58,76)
    if job.name=="search":
        rustle(s,tree,root,name,job.elapsed/job.duration,side,job.variant)
        return s,root
    when = timing.chop_time(job)
    fall = when-timing.BREAK
    ground = when-timing.LAND
    if fall<0:
        cuts = sum(when>=hit for hit in timing.STROKES)
        after = when-timing.STROKES[cuts-1] if cuts else 1
        offset = round(side*1.4*math.sin(after*30)*math.exp(-after*12))
        s.blit(tree,(38+offset,33),(0,0,41,34))
        s.blit(tree,(38,67),(0,34,41,11))
        if cuts:
            notch = root+V(-side*2,-5)
            pg.draw.line(s,"#482b27",xy(notch),xy(notch+V(side*cuts*.76,0)),2)
            pg.draw.line(s,"#fccc74",xy(notch-V(0,1)),xy(notch+V(side*cuts*.66,-1)))
            for j in range(4):
                u = after/(.24+.036*j)
                if u<1:
                    p = notch+V(-side*(3+j)*u,4*u-(2+j)*math.sin(u*math.pi))
                    pg.draw.line(s,("#ffd381","#c57236")[j%2],xy(p),xy(p+V(1,0)))
    else:
        if ground<.69:
            s.blit(tree,(38,72),(0,39,41,6))
            pg.draw.ellipse(s,"#55312d",(55,70,7,4))
            pg.draw.ellipse(s,"#ffc675",(56,70,5,3))
            s.set_at((58,71),"#be753d")
        if ground<.54:
            f = min(1.,fall/(timing.LAND-timing.BREAK))
            bounce = math.sin(min(1,max(0,ground/.23))*math.pi)
            angle = side*(84*(.13*f+.87*f**2.4)-7*bounce)
            shadow = round(30*math.sin(abs(angle)*math.pi/180))
            if shadow>4:
                pg.draw.ellipse(s,"#435038",(58 if side>0 else 58-shadow,74,shadow,5))
            top = tree.subsurface((0,0,41,39))
            layer = pg.Surface(s.get_size(),pg.SRCALPHA)
            tilted(layer,top,root-V(0,4),angle,1.8*f-bounce)
            layer.set_alpha(round(255*(1-ease(ground,.22,.54))))
            s.blit(layer,(0,0))
        litter(s,root+V(12*side,0),name,ground+.11,side,11,19)
        if 0<=ground<.53:
            for j in range(13):
                u = ground/.53
                pt = root+V(side*(6+j*2+u*(j%5)),2-(3+j%6)*math.sin(math.pi*u))
                pg.draw.circle(s,("#ecbc76","#a36f44","#ffdd93")[j%3],xy(pt),1+int(u<.34))
        if .25<ground and when<timing.LIFT:
            u = ease(ground,.25,.54)
            pic = keepsakes.icon(forage.WOODPILE)
            if u<1:
                pic = pic.copy()
                pic.set_alpha(round(255*u))
            s.blit(pic,(round(49+side*5*(1-u)),60))
    return s,root
