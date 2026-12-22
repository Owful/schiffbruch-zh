"""Plant clocks run in active seconds. A fallow field has no plant."""
from functools import lru_cache
from . import ecology, forage as f, seasons

PHASES = ("幼苗","生长","成熟","衰老","枯萎")
PERIOD = {-1:620,29:1575,38:390,147:950,149:1100,f.HERB:850,f.REED:740,f.CAP:480,
          25:3800,26:3600,27:3950,28:3100,34:6200}


def kind(g,p):
    t = g.tile(*p)
    if t.obj in (*ecology.TREES,29,38) and not t.unfinished and not t.fallow:
        return t.obj
    if t.obj==-1 and t.cache<0:
        if g.finds.get(p) in f.PLANTS:
            return g.finds[p]
        if p in g.flowers and p not in g.finds:
            return -1


def start(g,p,age):
    k = kind(g,p)
    if k is not None:
        g.plants[p] = (k,age)


def seed(g):
    from .model import variation
    for x,col in enumerate(g.tiles):
        for y,t in enumerate(col):
            p = x,y
            k = kind(g,p)
            if k is None:
                continue
            n = variation(g.seed+319,x,y)%1000
            age = (.06+n/1250) if k!=38 else .36
            if n>948 and k!=38:
                age = .86+n%13/100
            if k==29 and t.crop==0:
                age = .35+n/2600
            if k in ecology.TREES and ecology.species(g,p)=="枯木":
                age = .91
            start(g,p,age)


def age_at(g,p):
    k,a = g.plants.get(p,(None,.45))
    return a if k==kind(g,p) else .45


def stage(g,p):
    k = kind(g,p)
    if k is None:
        return 2
    t = g.tile(*p)
    age = age_at(g,p)
    if k==38 and t.crop>0:
        return int(t.crop<=82)
    if k==38:
        age = max(.34,age)
    return 0 if age<.11 else 1 if age<.32 else 2 if age<.74 else 3 if age<.9 else 4


def advance(g,dt):
    g.growth_time += dt
    if g.growth_time<1:
        return
    dt,g.growth_time = g.growth_time,0.
    rate = seasons.sapling(g.season,g.weather)
    for p,(k,age) in tuple(g.plants.items()):
        if kind(g,p)!=k:
            del g.plants[p]
            continue
        if any(j and j.target==p for j in (g.job,g.queued)):
            continue
        old = stage(g,p)
        period = PERIOD[k]
        if k in ecology.TREES:
            period += sum(map(ord,ecology.species(g,p)))%12*95
        age += dt*rate/period
        if k==38:
            age = min(.31,age) if g.tile(*p).crop>0 else min(.999,max(.34,age))
        elif age>=1:
            age = 0.
            if k in ecology.TREES and ecology.species(g,p)=='枯木':
                g.cultivars[p] = '金合欢'
        g.plants[p] = k,age
        current = stage(g,p)
        if current!=old:
            # Age only unclaimed materials. A half-searched plant must not refill.
            patch = g.patches.get(p)
            if current==4 and patch and patch.items:
                patch.items = tuple(f.DEADWOOD if i==143 and k in ecology.TREES else f.DRY for i in patch.items)
            if k==-1:  # flowers and their traces are baked into the ground layer
                g.changed += 1


def stock(g,p,items,cycle):
    k = kind(g,p)
    if g.regrow.get(p,0)>g.day and k in f.PLANTS:
        return ()
    if k is None:
        return items
    phase = stage(g,p)
    if phase==2 and k in ecology.TREES:
        return items
    return roll(g.seed+701*p[0]+503*p[1]+1009*cycle,k,phase,items,bool(g.tile(*p).crop))


@lru_cache(4096)
def roll(seed,k,phase,items,fruiting_delay):
    from random import Random
    rng = Random(seed)
    if phase==0:
        return (147,) if rng.random()<.42 else ()
    if phase==1:
        return (147,143) if rng.random()<.57 else (147,)
    if phase==4:
        return (f.DRY,)*(1+rng.randrange(2))+((f.DEADWOOD,) if k in ecology.TREES else ())
    if phase==3:
        return (f.DRY,)+tuple(i for i in items[:2] if rng.random()<.58)
    if k in (29,38):
        return (147,) if fruiting_delay else (147,143)
    return ((f.HERB if k==-1 else k),)+((147,) if rng.random()<.46 else ())


@lru_cache(520)
def portrait(src,phase):
    """Keep the original canvas and foot anchor, including for animated cels."""
    if phase==2:
        return src
    import pygame as pg
    w,h = src.get_size()
    size = (.48,.76,1.,.94,.71)[phase]
    s = pg.Surface((w,h),pg.SRCALPHA)
    pic = pg.transform.scale_by(src,size)
    if phase>=3:
        tmp = pg.Surface(pic.get_size(),pg.SRCALPHA)
        tmp.blit(pic,(0,0))
        pic = tmp
        if phase==4:
            pic = pg.transform.grayscale(pic)
        pic.fill((255,206 if phase==3 else 186,126,255),special_flags=pg.BLEND_RGBA_MULT)
    s.blit(pic,pic.get_rect(midbottom=(w//2,h-round((1-size)*min(h*.12,4)))))
    return s


def save(g):
    return dict(plants=[[x,y,v] for (x,y),v in g.plants.items() if kind(g,(x,y))==v[0]],
                piles=[[x,y,v] for (x,y),v in g.piles.items()],growth_time=g.growth_time)


def restore(g,data):
    if "plants" not in data:
        seed(g)
    g.growth_time = data.get("growth_time",0.)
    if not 0<=g.growth_time<1:
        raise ValueError("生长时钟错误")
    for p,(k,age) in ecology.rows(data,"plants"):
        if k not in PERIOD or not 0<=age<1:
            raise ValueError("植物年龄错误")
        if kind(g,p)==k:
            g.plants[p] = k,age
    for p,v in ecology.rows(data,"piles"):
        if (g.finds.get(p)!=f.WOODPILE or not 1<=len(v)<=12
                or any(i not in (143,144,f.HARDWOOD,f.DEADWOOD,f.DRY) for i in v)):
            raise ValueError("木料记录错误")
        g.piles[p] = tuple(v)
