"""Ground-level pixels. None of these details add a collision or pick target."""
from functools import lru_cache
from random import Random
import math

import pygame as pg

from .habitats import BEACH, MARSH, FOREST, GROVE, MEADOW, DRY, ROCK
from .model import LAKE, variation
from .relief import ALPHA, PATCHES, blend
from .terrain import CHANNELS, DIRECTIONS, MOUTH, SPRING
from . import seasons

SEA, LAKE_COLOR = (35, 106, 140), (39, 135, 143)
TURF = (('#a38247','#8e9b42','#d5c367'), ('#285f50','#519e59','#b4cc69'),
        ('#29583e','#4b9142','#91be43'), ('#61803a','#89a845','#cbda64'),
        ('#616344','#9b9a51','#d4ca76'), ('#966936','#c09241','#f0ce72'),
        ('#204a46','#418356','#85b85e'))


def sprite(w, h):
    dst = pg.Surface((w,h))
    dst.fill(ALPHA)
    dst.set_colorkey(ALPHA)
    return dst


def stone(s, x, y, w, h):
    pg.draw.ellipse(s,'#5c604b',(x-w,y-h//3,2*w+3,h//3+2))
    top, left, right = (x-w//2,y-h), (x-w,y-1), (x+w,y-1)
    tip, ridge = (x+w//2,y-h+1), (x+1,y-h//2)
    pg.draw.polygon(s,'#57565b',[left,top,tip,right,(x+1,y)])
    pg.draw.polygon(s,'#888682',[left,top,ridge,(x-1,y-1)])
    pg.draw.polygon(s,'#b9b4a1',[left,top,tip,ridge])
    pg.draw.line(s,'#e2d3aa',top,(x+1,y-h))


def debris(s, r, x, y):
    # Bleached branches, scallops and the occasional starfish on the tide line.
    prop = r.randrange(6)
    if prop == 0:
        pg.draw.line(s,'#a37b50',(x-8,y+3),(x+6,y-1),3)
        pg.draw.line(s,'#926140',(x-2,y+1),(x+1,y-4))
        pg.draw.line(s,'#f9dc94',(x-8,y+1),(x+6,y-3))
    elif prop == 1:
        for dx,dy in ((-3,-1),(3,-1),(2,2),(-2,2),(0,-3)):
            pg.draw.line(s,'#d16839',(x,y),(x+dx,y+dy))
        s.set_at((x,y),'#ffb15c')
    else:
        pg.draw.ellipse(s,'#b88558',(x-2,y,5,2))
        pg.draw.ellipse(s,'#ffebbf',(x-2,y-1,4,2))
        s.set_at((x,y),'#ecaa7c')


@lru_cache(maxsize=1024)
def cover(zone, variant, occupied=False, season=seasons.SUMMER, flowering=None):
    s = sprite(49,31)
    r = Random(variant*349+zone*89)
    dark, mid, high = TURF[zone]
    if zone!=BEACH:
        if season==seasons.AUTUMN:
            dark,mid,high = ("#754e3b","#c0772e","#efc154") if zone!=MARSH else ("#634c36","#a1833f","#d7b860")
        elif season==seasons.WINTER:
            dark,mid,high = "#637687","#8c9fa7","#edf9fa"
    # Keep gaps between patches, especially along potential building sites.
    u = r.choice((-1,1))*r.randrange(5,13)
    x, y = 24+u, 20+r.randrange(-3,4)
    if flowering is None:
        flowering = not occupied and zone in (MARSH,GROVE,MEADOW,FOREST) and variant%5==2
    if flowering:
        tint = ("#da7389","#ffbc40","#c77947","#a18f88")[season]
        for j in range(4):
            u,v = x+r.randrange(-7,8),y+r.randrange(-3,4)
            pg.draw.line(s,"#407947",(u-1,v+2),(u,v))
            pg.draw.line(s,tint,(u-1,v),(u+1,v))
            pg.draw.line(s,"#fff1db",(u,v-1),(u,v))
    if zone == BEACH:
        for _ in range(r.randrange(3,9)):
            px, py = x+r.randrange(-7,8),y+r.randrange(-3,3)
            pg.draw.line(s,'#c6955e',(px,py),(px+1,py))
            s.set_at((px,py-1),'#f8dfa1')
        if variant%7:
            return s
    if zone == ROCK or (zone == DRY and variant%6 == 0):
        # Loose rocks belong to the finite search stock.
        if variant%3:
            return s
    if zone in (FOREST,GROVE,DRY):
        for _ in range(r.randrange(3,14)):
            px, py = x+r.randint(-10,10),y+r.randint(-4,4)
            colors = ('#829343','#caa149','#b58244','#dbbc6e','#60844b')
            if season==seasons.AUTUMN:
                colors = ('#944431','#e68729','#bb4a23','#efb63e','#a67237')
            elif season==seasons.WINTER:
                colors = ('#aec0c4','#f2faff','#8199a7')
            c = r.choice(colors)
            pg.draw.line(s,c,(px,py),(px+1,py-r.randint(0,1)))
    if season==seasons.WINTER and zone!=BEACH:
        for j in range(1+variant%4):
            u,v = x+r.randrange(-6,6),y+r.randrange(-3,3)
            pg.draw.ellipse(s,"#98afbf",(u-4,v-1,10,4))
            pg.draw.ellipse(s,"#ecf7fc",(u-5,v-2,10,4))
            pg.draw.line(s,"#ffffff",(u-3,v-2),(u+1,v-2))
    if variant%4 == 0 or (not occupied and variant%7 in (1,3)):
        return s
    for _ in range(r.randrange(2,6)):
        px,py = x+r.randint(-8,8),y+r.randint(-3,4)
        h = r.randint(2,4) if occupied else r.randint(2,7)
        pg.draw.line(s,dark,(px-2,py),(px+3,py))
        for j in (-3,0,3):
            pg.draw.line(s,mid,(px,py),(px+j,py-h+abs(j)//2))
            pg.draw.line(s,high,(px-1,py-1),(px+j-1,py-h+1))
        if zone == MARSH and h >= 5:
            pg.draw.line(s,'#567032',(px,py),(px+1,py-h-4))
            pg.draw.line(s,'#904e26',(px+1,py-h-5),(px+1,py-h-2),2)
            s.set_at((px+1,py-h-5),'#f5cf7a')
        elif flowering and season==seasons.SPRING and zone in (GROVE,MEADOW,FOREST) and variant%3 and h>2:
            c = ('#ffbccb','#fff1ea','#ffde70')[variant%3]
            pg.draw.line(s,c,(px-2,py-h),(px+1,py-h))
            pg.draw.line(s,c,(px,py-h-2),(px,py-h+1))
            s.set_at((px,py-h),'#ed9447')
        elif flowering and season==seasons.SUMMER and zone == MEADOW and variant%3 == 2 and h > 2:
            petals = ('#fff3c5','#ffd060','#eba7a2','#c0b4f3')[variant%4]
            pg.draw.line(s,petals,(px-2,py-h),(px+1,py-h))
            pg.draw.line(s,petals,(px,py-h-1),(px,py-h+1))
            s.set_at((px,py-h),'#e38a35')
        elif season!=seasons.WINTER and zone in (GROVE,FOREST) and variant%19 == 2:
            pg.draw.line(s,'#f6d8a4',(px,py),(px,py-3))
            pg.draw.ellipse(s,'#bf6935',(px-2,py-4,5,3))
            pg.draw.line(s,'#fbaf5b',(px-1,py-4),(px,py-4))
    return s


@lru_cache(maxsize=384)
def water(lake, mask, variant):
    """Foam is keyed to shared shore edges, never to a hidden neighbour."""
    dst = sprite(57,45)
    pg.draw.polygon(dst, LAKE_COLOR if lake else SEA, PATCHES[0])
    r = Random(variant*73+78)
    if lake:
        bands = ((17,'#31989a'),(10,'#3ba6a0'),(6,'#6da886'),(3,'#435f4b'),(1,'#929e64'))
    else:
        bands = ((21,'#227c96'),(15,'#2691a0'),(9,'#44aeb3'),(5,'#83c7bc'),(2,'#d0ead1'))
    lines = []
    for d in range(4):
        if mask & (1<<d):
            a,b = PATCHES[0][d], PATCHES[0][(d+1)%4]
            line = [a]
            for i in range(1,8):
                x,y = blend(a,b,i/8)
                line.append((x,y+r.randrange(-1,2)))
            lines.append(line+[b])
    for width,c in bands:
        for line in lines:
            pg.draw.lines(dst,c,False,line,width)
            for p in line:
                pg.draw.circle(dst,c,p,width//2)
    for _ in range(10):
        u,v = r.randrange(4,24),r.randrange(4,24)
        px,py = 27+u-v,16+(u+v)//2
        c = dst.get_at((px,py))[:3]
        pg.draw.line(dst,blend(c,(155,231,219),r.uniform(.06,.23)),(px,py),(px+r.randint(1,4),py))
    if mask and lake and variant%3 == 1:
        for x,y in ((23,30),(27,32),(31,29)):
            pg.draw.ellipse(dst,'#276656',(x-2,y,6,3))
            pg.draw.ellipse(dst,'#96bf61',(x-2,y,5,2))
        dst.set_at((26,31),'#ffe3bd')
    # Clip strokes at the water tile edges. Only the lake/sea side is painted.
    dst.blit(water_mask(), (0,0))
    return dst


@lru_cache(None)
def water_mask():
    mask = pg.Surface((57,45))
    mask.fill(ALPHA)
    mask.set_colorkey((0,0,0))
    pg.draw.polygon(mask, (0,0,0), PATCHES[0])
    return mask


def shore_mask(game, x, y):
    result = 0
    for d,(dx,dy) in enumerate(DIRECTIONS):
        if not (0 <= x+dx < 60 and 0 <= y+dy < 60):
            continue
        t = game.tile(x+dx,y+dy)
        if t.seen and t.art not in (1, LAKE) and (t.kind or not (1 <= t.obj <= 24)):
            result |= 1<<d
    return result


def glints(screen, spots, zoom, origin, elapsed):
    ox,oy = origin
    for x,y,phase,lake in spots:
        f = (elapsed*.48+phase*.013)%1
        if f > .78:
            continue
        x = round(ox + (x + 4*f)*zoom)
        y = round(oy + y*zoom)
        w = round((1.6 if lake else 3.2)*zoom*math.sin(f*4.03))
        if w > 0:
            pg.draw.line(screen, '#88ddd0' if lake else '#68bace', (x-w,y),(x+w,y))
            if w > 2:
                pg.draw.line(screen,'#aae1e1',(x+2,y-2),(x+4,y-2))


def surf(screen, waves, zoom, origin, elapsed):
    """Short, broken crests travel up the shallows then recede."""
    ox,oy = origin
    for x,y,d in waves:
        t = elapsed*2.3+.031*x+.028*y
        f = .5+.5*math.sin(t)
        ax,ay = PATCHES[0][d]
        bx,by = PATCHES[0][(d+1)%4]
        inset = .11+.31*f
        u = .45+.19*math.sin(t*.73)
        w = .12+.15*(1-f)
        def point(q):
            a,b = blend((ax,ay),(bx,by),q)
            return (round(ox+zoom*(x+(a-28)*(1-inset))),
                    round(oy+zoom*(y+(b-30)*(1-inset))))
        pg.draw.line(screen,'#c4efe3' if f<.55 else '#6fc9c3',point(u-w),point(u+w))
        if f < .6:
            pg.draw.line(screen,'#f1f2cb',point(u-.09),point(u+.05))


def outlet(kind, d, key=0):
    pts = PATCHES[kind]
    a,b = sorted((pts[d],pts[(d+1)%4]))
    # Sort in screen space, so upstream and downstream use identical rounding.
    offset = (key%13)-6 if key else 0
    return a[0]+14+offset, (a[1]+b[1])//2 + (offset//2)*(1 if b[1]>a[1] else -1)


def river_keys(game,x,y):
    tile = game.tile(x,y)
    start,end = CHANNELS[tile.obj]
    if 5 <= tile.obj <= 10 and tile.reverse:
        start,end = end,start
    def edge(d):
        if d is None:
            return 0
        dx,dy = DIRECTIONS[d]
        return variation(game.seed,2*x+dx,2*y+dy)
    return edge(start),variation(game.seed,2*x,2*y),edge(end)


@lru_cache(maxsize=512)
def channel(obj, reverse, keys=(0,0,0)):
    start,end = CHANNELS[obj]
    if 5 <= obj <= 10 and reverse:
        start,end = end,start
    kind = obj if obj <= 4 else 0
    middle = (28,22 if kind else 30)
    a = outlet(kind,start,keys[0]) if start is not None else middle
    b = outlet(kind,end,keys[2])
    r = Random(keys[1]+252)
    # Ease a bend towards the inside of its arc. The two banks have no
    # straight centre-line requirement on a terrace.
    dx,dy = r.randint(-6,6),r.randint(-3,3)
    if kind:
        dx,dy = 0,0
    control = (middle[0]+dx,middle[1]+dy)
    bend = r.uniform(-2.5,2.5) if not kind else 0.
    def point(i):
        f = i/16
        if kind in (3,4):
            return blend(a,b,f)[0], round(a[1]+(b[1]-a[1])*(f*.48+.52*(f*f*(3-2*f))))
        def curve(k):
            return a[k]*(1-f)**2+2*control[k]*f*(1-f)+b[k]*f*f
        ripple = bend*math.sin(2*math.pi*f)*math.sin(math.pi*f)
        return round(curve(0)+ripple),round(curve(1)-.47*ripple)
    return tuple(point(i) for i in range(17))


@lru_cache(maxsize=512)
def section_widths(obj,keys,flow=0):
    # Width varies independently of the bends. Neighbours agree at each end.
    start,mid,end = keys
    a = 6 if obj in SPRING else 3+start//17%4
    b = 10 if obj in MOUTH else 3+end//17%4
    pool = (mid//41%7)-2 if obj > 4 else -1
    return tuple(max(2,flow+round(a+(b-a)*i/16+math.sin(math.pi*i/16)**2*pool)) for i in range(17))


@lru_cache(maxsize=256)
def riverbed(obj, reverse, keys=(0,0,0),flow=0):
    s = sprite(57,45)
    path = channel(obj,reverse,keys)
    widths = section_widths(obj,keys,flow)
    r = Random(keys[1])
    for i,(x,y) in enumerate(path):
        w = widths[i]+r.randint(1,3)
        h = max(2,round(w*.65))
        pg.draw.ellipse(s,r.choice(('#528262','#5c8a65','#43795f')),(x-w,y-h,2*w+1,2*h+1))
    for i in range(2,15,2):
        x,y = path[i]
        side = r.choice((-1,1))
        v = round(y+side*(widths[i]*.62+1))
        if r.randrange(3)==0:
            stone(s,x,v,r.randint(2,4),r.randint(2,3))
        elif r.randrange(2):
            for j in (-2,0,2):
                pg.draw.line(s,'#486d40',(x,v),(x+j,v-r.randint(3,6)))
                pg.draw.line(s,'#a2bd57',(x-1,v-1),(x+j-1,v-r.randint(2,4)))
        else:
            pg.draw.ellipse(s,'#b8a775',(x-3,v-1,6,3))
    if obj in SPRING:
        stone(s,24,28,8,8)
        stone(s,34,29,5,5)
    if obj in (3,4):
        for i,side,size in ((4,-1,6),(5,1,7),(9,-1,5),(10,1,5),(13,-1,4)):
            x,y = path[i]
            stone(s,x+side*8,y+3,size,size+2)
    return s


@lru_cache(maxsize=768)
def stream(obj, reverse, frame, joins=0, keys=(0,0,0),flow=0):
    """The colour key also controls precise water picking. Banks are separate."""
    s = sprite(57,45)
    path = channel(obj,reverse,keys)
    widths = section_widths(obj,keys,flow)
    r = Random(keys[1]*13)
    fall = obj in (3,4)
    for inset,color in ((0,'#4c998a'),(1,'#44b6b0'),(3,'#299ba7'),(5,'#288397')):
        for i,(x,y) in enumerate(path):
            w = widths[i]-inset
            if w < 1:
                continue
            h = max(1,round(w*.68))
            pg.draw.ellipse(s,color,(x-w,y-h,2*w+1,2*h+1))
    for d in range(4):
        if joins & (1<<d):
            # Flood the bank between the bend and both corners of the shared
            # edge. Keep the channel's centre visible as a deeper current.
            a,b = PATCHES[0][d], PATCHES[0][(d+1)%4]
            edge = outlet(0,d)
            mid = blend(edge,path[8],.25)
            pg.draw.polygon(s,LAKE_COLOR,[a,b,path[8]])
            for p in path:
                pg.draw.polygon(s,LAKE_COLOR,[a if math.dist(a,p)<math.dist(b,p) else b,mid,p])
            pg.draw.lines(s,'#329ca7',False,path,3)
    if not fall and not joins and obj not in MOUTH and keys[1]%3:
        for _ in range(1+keys[1]%3):
            i = r.randrange(3,14)
            x,y = path[i]
            y += r.choice((-1,1))*max(1,round(widths[i]*.48))
            pg.draw.ellipse(s,'#496b65',(x-2,y-1,5,3))
            pg.draw.line(s,'#d2c9a8',(x-1,y-1),(x+1,y-1))
            s.set_at((x+2,y+1),'#bce9db')
    if fall:
        x,y = path[13]
        pg.draw.ellipse(s,'#77dcd2',(x-8,y-3,17,8))
        for dx in range(-4,5,2):
            i = (dx*7+frame)%8
            points = [(u+dx,v) for u,v in path[2+i:7+i]]
            pg.draw.lines(s, '#e7ffff' if dx%4 else '#9aebe8',False,points,2)
        for j in range(10):
            dx = j*7%15-7
            dy = (frame*2+j*5)%7-4
            pg.draw.circle(s,'#d6ffec',(x+dx,y+dy),1)
    for j in range(2):
        i = (frame*2+5*j)%16
        x,y = path[i]
        x += j-1
        pg.draw.line(s,'#b3ebda' if j else '#68d4cd',(x-1,y),(x+1,y))
    return s


def connections(game,x,y):
    return sum(1<<d for d,(dx,dy) in enumerate(DIRECTIONS)
               if 0 <= x+dx < 60 and 0 <= y+dy < 60 and game.tile(x+dx,y+dy).seen
               and game.tile(x+dx,y+dy).art == LAKE)


@lru_cache(1024)
def traces(items,variant):
    """Small, unmarked objects, kept distinct from full-size direct pickups."""
    from . import forage as f
    s = sprite(45,24)
    offsets = ((-8,2),(-2,3),(-4,-1),(4,-3),(-12,-3))
    for j,item in enumerate(items):
        dx,dy = offsets[len(items)-1-j]
        x,y = 22+dx*(1 if variant%2 else -1)+(variant%3-1)*3,12+dy+variant//3-2
        if item==145:
            stone(s,x,y,2 if j%2 else 3,2+j%2)
        elif item in (143,f.DRIFT):
            lean = 1 if variant%3 else -1
            pg.draw.line(s,'#664931',(x-3*lean,y),(x+3*lean,y-3),2)
            pg.draw.line(s,'#b89059',(x-3*lean,y-1),(x+3*lean,y-4))
            pg.draw.line(s,'#89512b',(x,y-2),(x,y-4))
        elif item==149:
            pg.draw.ellipse(s,'#345539',(x-4,y-3,9,4),1)
            pg.draw.line(s,'#a4ba51',(x-3,y-3),(x,y-2))
        else:
            from .keepsakes import icon
            s.blit(pg.transform.scale(icon(item),(7,6)),(x-3,y-5))
    return s
