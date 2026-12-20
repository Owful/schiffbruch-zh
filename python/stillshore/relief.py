"""Terrain colours and contour lines shared by the walking view and both maps."""
from functools import lru_cache
import math
from random import Random

import pygame as pg

from .model import CORNER_RISE, TILE_SHAPES, LAKE
from . import seasons

# A game scale, not a change to the stored terrain or the projection.
METRES = 10
NAMES = ("海岸", "低地", "丘陵", "高地")
LAND = ((212, 181, 119), (75, 143, 103), (135, 167, 85), (185, 181, 104))
MAP = ((219, 178, 117), (54, 138, 114), (157, 184, 87), (235, 204, 121))
INK = (22, 47, 49)
CREAM = (255, 236, 170)
# The exact, shared diamond belongs to the 56 x 28 projection. Old sheets
# include a one-pixel overlap. There is no grid underneath these patches.
PATCHES = tuple(tuple((x + 28, y + 30) for x, y in shape) for shape in TILE_SHAPES)
ALPHA = (255, 0, 255)
# Sunlit sand, reed beds, forest floor, pasture, exposed rock, straw, shade.
TINTS = ((253, 213, 149), (38, 153, 121), (49, 129, 72), (159, 194, 71),
         (126, 134, 128), (228, 170, 69), (46, 104, 99))
SEASON_TINTS = (
    ((255,220,159),(57,158,124),(81,148,68),(184,210,93),(139,143,121),(222,182,84),(65,123,109)),
    TINTS,
    ((242,190,116),(116,143,85),(158,113,59),(227,165,61),(147,124,102),(219,139,59),(133,91,62)),
    ((216,201,171),(118,178,184),(160,185,192),(211,224,211),(165,182,201),(204,201,172),(126,159,177)),
)


def blend(a, b, f):
    return tuple(round(x+(y-x)*f) for x,y in zip(a,b))


def tone(color, delta):
    return tuple(min(255, max(0, round(v+delta))) for v in color)


def level(palette, h):
    if h < 4:
        return palette[max(0, h)]
    return blend((191, 153, 107), (240, 237, 211), min(1, (h-4)/3))


def metres(h):
    return math.floor(h * METRES + .5)


def caption(tile):
    if tile.art == LAKE:
        return "湖泊"
    if tile.art == 1:
        return "海面"
    if tile.kind:
        return "山坡"
    if tile.art == 2:
        return "沙滩"
    if tile.art == 3:
        return "泥滩"
    return NAMES[tile.height] if tile.height < len(NAMES) else "山地"


def height_range(tile):
    low = tile.height * METRES
    return f"{low}–{low + METRES} 米" if tile.kind else f"{low} 米"


@lru_cache(None)
def edges(kind):
    """Pairs of low and high corners, consistently ordered around each slope."""
    h=CORNER_RISE[kind]
    pairs=((0,1),(1,2),(2,3),(3,0))
    return tuple((i,j) if h[i]<h[j] else (j,i) for i,j in pairs if h[i]!=h[j])


def section(pts, kind, f):
    return [blend(pts[a],pts[b],f) for a,b in edges(kind)]


def uphill(kind):
    h=CORNER_RISE[kind]
    return h[2]-h[0], h[3]-h[1]


def contour(dst, pts, kind, color, width=1):
    # An isoline halfway between levels meets the same point on both
    # adjacent tiles, including the four triangular bends of a ridge.
    a,b=section(pts,kind,.5)
    pg.draw.line(dst,color,a,b,width)


def grade(x,y):
    # Low-frequency changes break up large uniform grass plateaus.
    return round(2.5*math.sin(x*.60+y*.31)+2*math.cos(y*.84-x*.43))


def surface_color(height,wet,chart):
    c=level(MAP if chart else LAND, height)
    return blend(c,(43,117,94),.07) if wet and not chart else c


@lru_cache(None)
def slope_mask(kind):
    """Rasterise each of the twelve shapes once, independent of palette."""
    pts = PATCHES[kind]
    surface = pg.Surface((57, 45), pg.SRCALPHA)
    pg.draw.polygon(surface, (255, 255, 255), pts)
    a, b = section(pts, kind, 0)
    c, d = section(pts, kind, 1)
    ux, uy = b[0]-a[0]+d[0]-c[0], b[1]-a[1]+d[1]-c[1]
    divisor = (c[0]-a[0])*uy - (c[1]-a[1])*ux
    pixels = []
    for x in range(57):
        for y in range(45):
            pct = ((x-a[0])*uy - (y-a[1])*ux) / divisor
            if 0 <= pct <= 1 and surface.get_at((x, y)).a:
                pixels.append(((x, y), round(100*pct)))
    return pixels


def slope_paint(dst,pts,kind,lo,hi,chart):
    # Fill both sides of the strip on a triangular turn. A corner with
    # three equal vertices includes a small flat area on its inside.
    h=CORNER_RISE[kind]
    dx,dy=uphill(kind)
    shade=dx*13+dy*13
    if sum(h)==1:
        pg.draw.polygon(dst,lo,pts)
    else:
        pg.draw.polygon(dst,hi,pts)
    if chart:
        bands=[(0,lo),(.5,tone(lo,shade-8)),(.72,tone(hi,shade)),(1.,hi)]
        prev=section(pts,kind,0)
        for f,color in bands[1:]:
            end=section(pts,kind,f)
            pg.draw.polygon(dst,color,[prev[0],end[0],end[1],prev[1]])
            prev=end
        return
    else:
        face=blend(lo,hi,.48)
        # A low sun from screen left. Mossy foot, weathered soil, grassy lip.
        stone=blend(face,(116,96,71),.32 if dy<1 else .19)
        if dy==1:
            stone=blend(stone,hi,.26)
        bands=[(0,lo),(.10,tone(lo,-11)),(.21,tone(blend(lo,stone,.55),shade-21)),
               (.40,tone(stone,shade-11)),(.55,tone(stone,shade)),
               (.66,tone(blend(stone,hi,.43),shade+2)),
               (.78,tone(hi,shade*.52-8)),(.90,tone(hi,shade*.48+8)),
               (.95,tone(hi,shade*.26+22)),(1.,hi)]
    # Rasterise along the slope instead of rounding every band separately.
    # This avoids pale diagonal cracks on shared edges and on 2-pixel ridges.
    ramp=[next(color for f,color in bands if f>=i/100) for i in range(101)]
    for xy, index in slope_mask(kind):
        dst.set_at(xy, ramp[index])


@lru_cache(maxsize=1024)
def ground_patch(height, kind, wet, chart, variant, habitat=None, season=seasons.SUMMER):
    dst=pg.Surface((57,45))
    dst.fill(ALPHA)
    dst.set_colorkey(ALPHA)
    pts=PATCHES[kind]
    lo=surface_color(height,wet,chart)
    hi=surface_color(height+1,wet,chart)
    if not chart and season==seasons.SPRING and (wet or height):
        lo,hi = blend(lo,(134,196,94),.35),blend(hi,(197,224,109),.36)
    if not chart and season==seasons.WINTER:
        lo = blend(lo, (208,221,232) if height else (183,192,199), .73 if height else .44)
        hi = blend(hi, (235,242,247), .82)
    if not chart and season==seasons.AUTUMN:
        lo,hi = blend(lo,(183,127,54),.54),blend(hi,(227,173,82),.55)
    if habitat is not None and not chart:
        tint = SEASON_TINTS[season][habitat]
        lo = blend(lo, tint, .47 if not kind else .24)
        hi = blend(hi, tint, .30 if height else .07)
    delta=0 if chart or kind else (variant-4)*1.3
    lo,hi=tone(lo,delta),tone(hi,delta)
    rng=Random(kind*251+variant*17+height*61)
    if kind:
        slope_paint(dst,pts,kind,lo,hi,False)
        if not chart:
            # Short grass fringes and irregular stone facets follow the
            # grade, leaving the level ground free from grid markings.
            for _ in range(46):
                f=rng.random()
                a,b=section(pts,kind,f)
                x,y=blend(a,b,rng.random())
                base=dst.get_at((x,y))[:3]
                if base==ALPHA:continue
                color=tone(base,rng.choice((-16,-11,10,16)))
                dst.set_at((x,y),color)
                if 0<x<55 and dst.get_at((x+1,y))[:3]!=ALPHA:
                    dst.set_at((x+1,y),color)
            for _ in range(6):
                a,b=section(pts,kind,rng.uniform(.20,.72))
                u=rng.uniform(.04,.68)
                p,q=blend(a,b,u),blend(a,b,u+rng.uniform(.065,.24))
                c=dst.get_at(p)[:3]
                if c!=ALPHA:pg.draw.line(dst,tone(c,rng.choice((-17,15))),p,q)
    else:
        pg.draw.polygon(dst,lo,pts)
        if not chart:
            for i in range(74):
                u,v=rng.randrange(1,28),rng.randrange(1,28)
                x,y=28+u-v,16+(u+v)//2
                c=tone(lo,rng.choice((-15,-10,-6,4,7,13,18)))
                pg.draw.line(dst,c,(x,y),(x+rng.randrange(3),y))
            for i in range(5 if height else 0):
                u,v=rng.randrange(4,24),rng.randrange(4,24)
                x,y=28+u-v,16+(u+v)//2
                if height>=3 and i==0:
                    pg.draw.line(dst,tone(lo,-24),(x-1,y),(x+3,y))
                    pg.draw.line(dst,tone(lo,27),(x,y-1),(x+2,y-1))
                else:
                    dst.set_at((x-1,y-1),tone(lo,13))
                    dst.set_at((x,y),tone(lo,-16))
                    dst.set_at((x+1,y-2),tone(lo,23))
                    dst.set_at((x+1,y-1),tone(lo,-9))
    if chart and kind:
        contour(dst,pts,kind,(56,65,48))
    return dst


def paint(dst,tile,x,y,origin,chart,habitat=None,season=seasons.SUMMER):
    variant=0 if chart else (x+2*y)%2 if tile.kind else max(0,min(8,grade(x,y)+4))
    patch=ground_patch(tile.height,tile.kind,tile.art==4,chart,variant,habitat,season)
    dst.blit(patch,origin)


@lru_cache(maxsize=512)
def transition(center, left, up, right, down, season=seasons.SUMMER):
    """Interpolate plant colours between adjacent flat cells, preserving grain."""
    colors = [SEASON_TINTS[season][k] for k in (center,left,up,right,down)]
    small = pg.Surface((9,5))
    for col in range(9):
        for row in range(5):
            # Project the sample back onto the two ground axes.
            u,v = (col-4)/8+(row-2)/4, (row-2)/4-(col-4)/8
            a = colors[1 if u < 0 else 3]
            b = colors[2 if v < 0 else 4]
            total = abs(u)+abs(v)
            edge = blend(a,b,abs(v)/total) if total else colors[0]
            small.set_at((col,row),blend(colors[0],edge,min(1,total)))
    result = pg.transform.smoothscale(small,(57,29))
    rng = Random(781*center+38*up+down)
    for _ in range(128):
        x,y = rng.randrange(1,55),rng.randrange(1,28)
        c = tone(result.get_at((x,y))[:3],rng.choice((-22,-15,14,24)))
        pg.draw.line(result,c,(x,y),(x+rng.randrange(3),y))
    mask = pg.Surface(result.get_size())
    mask.fill(ALPHA)
    pg.draw.polygon(mask,(0,0,0),[(0,14),(28,0),(56,14),(28,28)])
    mask.set_colorkey((0,0,0))
    result.blit(mask,(0,0))
    result.set_colorkey(ALPHA)
    result.set_alpha(120)
    return result


@lru_cache(maxsize=96)
def bank_soil(mask,variant):
    """Feather the outside of the floodplain, keeping shared edges moist."""
    result = pg.Surface((57,29),pg.SRCALPHA)
    rng = Random(771+variant)
    for y in range(29):
        for x in range(abs(y-14)*2,57-abs(y-14)*2):
            u,v = x/56+y/28-.5, y/28-x/56+.5
            margin = min((d for k,d in enumerate((u,v,1-u,1-v)) if not mask & (1<<k)),default=1.)
            edge = math.sin(x*.34+variant)+math.cos(.57*y-variant)
            wet = min(1.,max(0.,.15+margin*3.5+edge*.14))
            color = tone((39,106,85),rng.randrange(-14,13))
            result.set_at((x,y),(*color,round(108*wet)))
    for _ in range(8):
        u,v = rng.randrange(6,22),rng.randrange(6,22)
        x,y = 28+u-v,(u+v)//2
        pg.draw.line(result,(49,95,64,117),(x-2,y),(x+3,y))
        pg.draw.line(result,(174,203,141,140),(x,y-1),(x+1,y-1))
    return result


def arrow(dst,center,kind,size=9):
    """Point towards the higher corner or edge in plan view."""
    dx,dy=uphill(kind)
    length=math.hypot(dx,dy*.5)
    if not length:return
    dx,dy=dx/length,dy*.5/length
    def p(u,v):
        return round(center[0]+u*dx-v*dy), round(center[1]+u*dy+v*dx)
    a,b=p(-size,0),p(size,0)
    tips=[p(.28*size,-.63*size),b,p(.28*size,.63*size)]
    for c,w in ((INK,5),(CREAM,2)):
        pg.draw.line(dst,c,a,b,w)
        pg.draw.lines(dst,c,False,tips,w)

def mark_slopes(surface, game, x0, y0):
    """Draw sparse fall-line arrows on already explored open slopes."""
    clip=surface.get_rect().inflate(24,24)
    for x, column in enumerate(game.tiles):
        for y,t in enumerate(column):
            if not t.seen or not t.kind or t.obj!=-1 or t.cache>=0:
                continue
            if (x+2*y)%4:continue
            wx,wy=game.world_position(x,y)
            p=round(wx-x0),round(wy-y0)
            if clip.collidepoint(p):arrow(surface,p,t.kind,6)


def target_metres(game, pos):
    # A traveller can stop partway up a slope, away from its centre.
    return metres(game.elevation() if pos == game.position else game.elevation(*pos))


def relative(game, pos):
    difference = target_metres(game, pos) - metres(game.elevation())
    if difference==0:return "与脚下同高"
    return f"比脚下{'高' if difference>0 else '低'} {abs(difference)} 米"


def peak_icon(dst,x,y,col):
    pg.draw.lines(dst,col,False,[(x,y+14),(x+9,y+1),(x+14,y+8),(x+17,y+4),(x+24,y+14),(x,y+14)],2)
    pg.draw.lines(dst,col,False,[(x+5,y+8),(x+9,y+6),(x+12,y+8)],1)


@lru_cache(None)
def shadow(obj):
    """Seat a tree or shrub against the turf; keep its base readable uphill."""
    w = 28 if obj in (34, 39, 43, 44, 45) else 20 if obj in (28, 29) else 23
    s = pg.Surface((w, 10), pg.SRCALPHA)
    pg.draw.ellipse(s, (19, 42, 33, 50), (1, 2, w-2, 6))
    pg.draw.ellipse(s, (22, 42, 32, 86), (w//4, 3, w//2+3, 4))
    return s


def route_profile(game):
    """Distance and elevation along the explored part of the actual walk."""
    x, y = game.x, game.y
    samples = [(0., metres(game.elevation()))]
    for u, v in game.known_route():
        step = math.hypot(x-u, y-v)
        if step:
            samples.append((samples[-1][0] + step, metres(game.elevation(u, v))))
        x, y = u, v
    return samples


def draw_profile(app):
    samples = route_profile(app.game)
    end = samples[-1][0]
    if end < 1.5:
        return
    heights = [h for _, h in samples]
    low, high = min(heights), max(heights)
    if high == low:
        return
    climb = sum(max(b-a, 0) for a, b in zip(heights, heights[1:]))
    descent = climb + heights[0] - heights[-1]
    heading = "前方地势" if len(samples) == len(app.game.route)+1 else "已探索路段"
    app.text(heading, 620, 666, 14, CREAM)
    details = [f"{action} {m} 米" for action, m in (("上行", climb), ("下行", descent)) if m]
    app.text("   ".join(details), 620, 689, 13, (193, 210, 199))
    # A fixed vertical scale for ordinary islands, fitted to taller legacy saves.
    scale = 35 / max(3*METRES, high-low)
    points = [(round(774 + 160*d/end), round(705 - scale*(h-low))) for d, h in samples]
    pg.draw.polygon(app.screen, (44, 79, 70), [(774, 708), *points, (934, 708)])
    pg.draw.lines(app.screen, (158, 200, 155), False, points, 2)
    pg.draw.circle(app.screen, CREAM, points[0], 4)
    pg.draw.circle(app.screen, CREAM, points[-1], 4, 2)
