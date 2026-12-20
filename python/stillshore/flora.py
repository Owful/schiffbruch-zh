"""Small native-resolution tree sprites, rooted at (20, 43) in a 41x45 cell."""
from functools import lru_cache
from random import Random

import pygame as pg

from .relief import ALPHA, blend
from . import seasons

# Bark, deep foliage, midtones, sun-facing leaves. The same light falls
# from screen left as on the terrain. Keep red reserved for ripe berries.
BARK = ('#432f30', '#815036', '#b47a43', '#ebb060')
LEAVES = {
    "椰树": ("#143e39", "#1d6648", "#36a353", "#8aca4b", "#dfeb6a"),
    "芭蕉": ("#194a39", "#29794a", "#54a739", "#a1d342", "#e6ef7b"),
    "榕树": ("#123e36", "#166349", "#248252", "#68ae4c", "#b2da65"),
    "阔叶树": ("#234639", "#306840", "#589643", "#9ac34b", "#dbe874"),
    "海桐": ("#20493b", "#286747", "#478854", "#89b968", "#d6de83"),
    "山松": ("#203d38", "#29564b", "#357967", "#68a475", "#c0ce86"),
    "水杉": ("#133f3e", "#196257", "#288976", "#61b983", "#a4db85"),
    "蓝花楹": ("#2b354b", "#475788", "#7372ad", "#b292db", "#ecc3f5"),
    "风剪松": ("#293c38", "#3c5642", "#67834d", "#9fb665", "#e3df82"),
    "金合欢": ("#5c4530", "#9a662f", "#ca8b2c", "#f6c547", "#ffeb89"),
}


def limb(s, points, width):
    for shift, size, color in ((0, width+2, BARK[0]), (0, width, BARK[1]), (-1, 1, BARK[2])):
        pg.draw.lines(s, color, False, [(x+shift, y) for x, y in points], size)


def frond(s, p, side, dx, dy, arc, thick, palette, banana):
    x, y = p
    # Parallel tapering leaflets, cut by occasional slots along their tips.
    path = []
    for n in range(dx+1):
        f = n/dx
        py = round(y+dy*f-4*arc*f*(1-f))
        path.append((x+n*side, py))
    for n, (u, v) in enumerate(path):
        width = max(1, round(thick*(1-abs(n/dx-.55)*1.6)))
        if n % (6 if banana else 4) == 2:
            width = max(0, width-2)
        pg.draw.line(s, palette[0], (u,v), (u+side,v+width+1))
        if width:
            pg.draw.line(s, palette[2 if side < 0 else 1], (u,v), (u+side,v+width))
    pg.draw.lines(s, palette[3 if side < 0 else 2], False, path)
    pg.draw.lines(s, palette[4 if side < 0 else 3], False, path[2:dx//2+1])


def palm(s, name, crown, lean, colors):
    banana = name == "芭蕉"
    x, y = crown
    if banana:
        for side in (-1, 1):
            limb(s, [(20,42),(20+4*side,34),(20+6*side,32)], 1)
    else:
        for j in range(6):
            p = blend((20,41), (x,y), j/7)
            pg.draw.line(s, BARK[3], (p[0]-1,p[1]), (p[0]+1,p[1]-1))
    for i, (dx,dy,arc) in enumerate(((8,-7,2),(10,-5,5),(16,0,4),(15,4,7),(13,10,4),(10,11,3))):
        side = -1 if i%2 else 1
        frond(s, (x,y), side, min(dx,18-side*(x-20)), dy, arc,
              6 if banana else 4, colors, banana)
    frond(s, (x,y), lean, 6, 9, 1, 4, colors, banana)


def tuft(s, rng, x, y, w, h, colors):
    """Build an irregular, highlighted canopy out of overlapping leaf clusters."""
    dark, base, mid, light, high = colors
    pg.draw.ellipse(s, dark, (x-w,y-h,2*w+1,2*h+3))
    pg.draw.ellipse(s, base, (x-w+1,y-h,2*w-1,2*h+1))
    for i in range(w+3):
        u = rng.randint(-w+2, w-2)
        v = rng.randrange(-h+1, 2)
        size = rng.randint(2, 3)
        pg.draw.circle(s, mid if v < 0 or u < 0 else base, (x+u,y+v), size)
        if v <= 0 and (u <= 0 or i % 3 == 0):
            pg.draw.line(s,light,(x+u-2,y+v-1),(x+u,y+v-2),2)
    for i in range(w):
        u, v = x+rng.randrange(-w,w), y+rng.randrange(-h,h+1)
        if s.get_at((u,v))[:3] == ALPHA:
            continue
        pg.draw.line(s, high if v < y and u < x else mid if v > y else light, (u,v),(u+1,v))


def conifer(s, rng, x, y, colors, slender):
    top = y-10
    dark, base, mid, light, high = colors
    for i in range(5):
        cy = min(35, top+26)-5*i
        w = (8 if slender else 11)-i
        x0 = x+(20-x)*(4-i)//5
        pts = [(x0,cy-8), (x0-w+2,cy-2), (x0-w,cy+1),
               (x0-w//2,cy), (x0-w//2-1,cy+2), (x0,cy+1),
               (x0+2,cy+3),(x0+4,cy), (x0+w,cy+1), (x0+w-2,cy-2)]
        pg.draw.polygon(s, dark, pts)
        pg.draw.polygon(s, base, [(x0,cy-9),(x0-w,cy),(x0-1,cy-2),(x0+3,cy+1),(x0+w-1,cy)])
        for j in range(3):
            v = cy-2*j
            reach = max(2, w-j*2)
            pg.draw.line(s,mid,(x0-reach+1,v-1),(x0+1,v-4),2)
            pg.draw.line(s,light,(x0-reach+1,v-2),(x0-reach//2,v-4))
            pg.draw.line(s,mid,(x0+1,v-4),(x0+reach-2,v-1))
            if rng.randrange(2):
                s.set_at((x0-reach+1,v-2), high)


def palette(name,season):
    if name in ("野果树","大榕树"):
        name = "阔叶树" if name=="野果树" else "榕树"
    if name=="枯木":
        return None
    if season==seasons.WINTER:
        if name in ("山松","风剪松","椰树","芭蕉"):
            return ("#1f3b4e","#285353","#477668","#95b9ae","#e2eff4")
        return ("#39435a","#44586a","#607e92","#9bb4c1","#dfeef1")
    if season==seasons.AUTUMN:
        if name in ("蓝花楹","水杉"):
            return ("#552f3a","#853632","#c14a27","#ef7633","#ffb04b")
        if name in ("阔叶树","金合欢"):
            return ("#5e3c2f","#914728","#c67628","#ffa631","#ffdb67")
        if name in ("海桐","榕树"):
            return ("#394330","#616329","#a89131","#deaa36","#f4d655")
    if season==seasons.SPRING:
        if name in ("蓝花楹","海桐"):
            return ("#5c3c60","#8f5179","#c173a2","#f49caf","#ffe1d7")
        if name in ("榕树","金合欢","阔叶树"):
            return ("#21453d","#34643f","#598e43","#97c851","#e1ef89")
        if name=="水杉":
            return ("#153e39","#266253","#4b9968","#8bc972","#cee89b")
    return LEAVES[name]


@lru_cache(maxsize=120)
def foliage(image,season):
    """Recolour leaves on legacy sprites while preserving fruit and timber."""
    if season==seasons.SUMMER:
        return image
    tints = ((149,211,74),None,(232,140,46),(174,207,227))
    key = image.get_colorkey()
    s = image.copy()
    for x in range(s.get_width()):
        top = True
        for y in range(s.get_height()):
            color = s.get_at((x,y))
            if color==key or not color.a:
                continue
            r,g,b = color[:3]
            if g>r*1.08 and g>b*1.15:
                if top and season==seasons.WINTER:
                    s.set_at((x,y),"#e3f3fb")
                else:
                    tint = tuple(round(c*(.35+g/380)) for c in tints[season])
                    s.set_at((x,y),blend((r,g,b),tint,.44 if not season else .76))
            top = False
    return s


@lru_cache(maxsize=768)
def tree(name, variant, frame, season=seasons.SUMMER):
    s = pg.Surface((41,45))
    s.fill(ALPHA)
    s.set_colorkey(ALPHA)
    rng = Random(variant*277+37)
    lean = (-1,1)[variant%2]
    sway = (0,1,0,-1)[frame]
    x, y = 20 + lean*2 + sway, 16 + (variant//2)*2
    # Paint the trunk first. All frames keep the feet on exactly the same pixel.
    if name == "芭蕉":
        y += 6
    if name in ("水杉","山松"):
        y += 4
    for v in (-4,4):
        pg.draw.line(s, BARK[0], (20,39),(20+v,43),2)
        pg.draw.line(s, BARK[2], (19,39),(20+v,42))
    limb(s, [(20,43),(20,33),(x-lean,26),(x,y)], 3)
    pg.draw.line(s,BARK[3],(19,40),(19,35))
    colors = palette(name,season)
    if name in ("椰树","芭蕉"):
        palm(s,name,(x,y),lean,colors)
    elif name in ("山松","水杉"):
        conifer(s,rng,x,y,colors,name=="水杉")
    elif name in ("枯木","风剪松","金合欢"):
        for j in (-1,1):
            limb(s,[(20,32),(x+j*7,26),(x+j*10,20)],1)
            pg.draw.line(s,BARK[0],(x+j*7,26),(x+j*6,20))
        limb(s,[(x,20),(x+lean*4,13),(x+lean*4,10)],1)
        if colors:
            tuft(s,rng,x-7,19,8,4,colors)
            tuft(s,rng,x+7,19,8,4,colors)
            tuft(s,rng,x+3*lean,14,10,4,colors)
    else:
        if name=="海桐":
            y += 5
        for j in (-1,1):
            limb(s,[(20,32),(x+j*5,27),(x+j*9,y+3)],1)
            if name=="榕树":
                for dx in (7,10,12):
                    u = x+j*dx
                    pg.draw.line(s,'#3e6337',(u,y+2),(u,rng.randint(29,37)))
            tuft(s,rng,x+j*8,y+4,7,6,colors)
        tuft(s,rng,x,y+2,9,7,colors)
        tuft(s,rng,x-3,y-4,8,6,colors)
        if name=="海桐":
            for i in range(6):
                u, v = rng.randrange(12,28), rng.randrange(y-4,y+6)
                pg.draw.line(s,'#fff3bd',(u,v),(u+1,v))
    if colors and season==seasons.SPRING and name in ("蓝花楹","海桐","阔叶树"):
        for _ in range(12):
            u,v = x+rng.randint(-12,12),y+rng.randint(-9,6)
            if s.get_at((u,v))[:3]!=ALPHA:
                pg.draw.line(s,'#ff9fb2',(u-1,v),(u+1,v))
                pg.draw.line(s,'#ffe7de',(u,v-1),(u,v))
    if season==seasons.WINTER:
        # Snow catches on upward facing branches, keeping gaps between boughs.
        for u in range(2,39):
            for v in range(1,32):
                if s.get_at((u,v))[:3]!=ALPHA and s.get_at((u,v-1))[:3]==ALPHA:
                    if rng.random()<.82:
                        pg.draw.line(s,"#effaff",(u,v-1),(u,v+1))
                    if name not in ("山松","水杉","风剪松"):
                        break
    return s
