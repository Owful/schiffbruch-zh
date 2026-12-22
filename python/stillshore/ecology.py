"""Finite, local foraging. Rendering and the simulated harvest read the same stock."""
from dataclasses import dataclass, asdict
from functools import lru_cache
from random import Random
import math
from . import forage as f, seasons, botany

BRANCH,STONE,LEAF,VINE = 143,145,147,149
TREES = (25,26,27,28,34)
LOOT = {f.DRY,f.DEADWOOD,f.HERB,BRANCH,STONE,LEAF,VINE,f.DRIFT,f.SHELL,f.FLINT,f.REED,f.CAP,f.RESIN,f.FRUIT,f.COCONUT}
# One minute here is a game minute. Sleeping also counts towards recovery.
def now(g):
    return (g.day-1)*1440+g.minute


@dataclass
class Patch:
    items: tuple
    ready: float
    refill: float
    cycle: int


@dataclass
class Root:
    obj: int
    name: str
    age: float = 0.


def species(g,p):
    from . import habitats
    return "大榕树" if g.tile(*p).obj==34 else habitats.tree_name(g,*p)


def context(g,p):
    from . import habitats as h
    t = g.tile(*p)
    if t.obj in TREES:
        return species(g,p)
    if t.obj in (36,37):
        return '船舱'
    if t.art==1:
        return "海面"
    if t.obj!=-1 and not 1<=t.obj<=24 or p==g.lamp_site or p in g.roots:
        return "空"
    zone = h.zone(g.seed,*p,t)
    if zone in (h.MEADOW,h.DRY,h.FOREST,h.GROVE):
        nearby = [g.tile(*n) for n in g.neighbors(*p)]
        if any(g.freshwater(n) for n in nearby):
            zone = h.MARSH
        elif sum(n.obj in TREES for n in nearby)>=2:
            zone = h.FOREST
    return h.NAMES[zone]


@lru_cache(8192)
def initial(seed,p,kind,cycle):
    # A draw from the simulation RNG must never depend on the camera.
    r = Random(seed*7727 + p[0]*193 + p[1]*569 + cycle*17917)
    if kind=='船舱':
        return (f.DRIFT,r.choice((VINE,BRANCH,LEAF)))
    if kind=="空":
        return ()
    if kind=="海面":
        return (f.DRIFT,) if r.random()<.24 else ()
    if kind=="潮汐滩":
        pool = [STONE,STONE,BRANCH,f.SHELL,f.DRIFT,LEAF]
    elif kind=="溪畔湿地":
        pool = [f.REED,STONE,STONE,BRANCH,VINE]
    elif kind=="岩岭":
        if r.random()<.57:
            return ()
        return (STONE,)*r.randint(2,4)+((f.FLINT,) if r.random()<.32 else ())
    elif kind in ("雨林","幽林"):
        pool = [BRANCH,BRANCH,VINE,LEAF,f.CAP,f.RESIN]
    elif kind=="花草甸":
        pool = [BRANCH,LEAF,STONE,BRANCH]
    elif kind=="干草坡":
        pool = [STONE,STONE,BRANCH,f.FLINT]
    else:
        items = [BRANCH]
        if kind=="椰树":
            items += [LEAF,f.COCONUT]
            if r.random()<.45:
                items.append(f.COCONUT)
        elif kind in ("野果树","芭蕉"):
            items += [f.FRUIT,LEAF]
            if kind=="野果树" or r.random()<.6:
                items.append(VINE)
        elif kind in ("榕树","大榕树","阔叶树","水杉","蓝花楹"):
            items += [VINE,BRANCH]
            if r.random()<.62:
                items.append(VINE)
        elif kind in ("山松","风剪松"):
            items += [f.RESIN,BRANCH]
        elif kind!="枯木":
            items.append(LEAF)
        else:
            items.append(BRANCH)
        r.shuffle(items)
        return tuple(items)
    if r.random() < (.62 if kind in ("花草甸","干草坡") else .48):
        return ()
    return tuple(r.choice(pool) for _ in range(r.choice((1,1,1,2,3))))


def stock(g,p):
    patch = g.patches.get(p)
    if patch and (patch.items or now(g)<patch.refill):
        return patch.items
    cycle = patch.cycle if patch else 0
    return botany.stock(g,p,initial(g.seed,p,context(g,p),cycle),cycle)


def wait(g,p):
    patch = g.patches.get(p)
    return max(0,math.ceil(patch.ready-now(g))) if patch and not patch.items else 0


def wait_label(g,p):
    minutes = wait(g,p)
    if minutes:
        if minutes+g.minute>=seasons.BEDTIME:
            return "明早再来"
        return f"{minutes//60}时{minutes%60:02}分后" if minutes>=60 else f"{minutes}分钟后"
    return ""


def pick_order(items):
    # Pull the ripe fruit first. Whatever is left is the very same search stock.
    return tuple(sorted(items,key=lambda i:i not in (f.COCONUT,f.FRUIT,f.RESIN)))


def harvest(g,job):
    from .model import NAMES
    p = job.target
    if wait(g,p):
        return
    old = g.patches.get(p)
    items = stock(g,p)
    tree = g.tile(*p).obj in TREES
    from . import shake
    count = min(len(items),shake.quantity(job) if tree else 1)
    if job.name=="pick" and tree:
        items = pick_order(items)
    rewards = items[:count]
    remaining = items[count:]
    deadline = 0. if remaining else now(g)+g.rng.randint(165,300)
    g.patches[p] = Patch(remaining,deadline,deadline,old.cycle+1 if old else 1)
    if not rewards:
        g.notify("这次没找到可用的东西。"+wait_label(g,p)+"再搜。")
        return
    for item in rewards:
        g.gain(item,1)
    prefix = "树下找到 " if tree else "找到 "
    if tree and job.grade:
        prefix = ("枝头都抖空了 · " if not remaining and job.grade==2 else "顺着树势 · ")+prefix
    receipt = "、".join(f"{NAMES[i]} ×{rewards.count(i)}" for i in dict.fromkeys(rewards))
    g.notify(prefix+receipt+("  ·  这里暂时搜空了" if not remaining else f" · 还剩 {len(remaining)} 件"))
    g.journal.mark("search")
    if any(i in rewards for i in (f.FRUIT,f.COCONUT)):
        g.journal.mark("orchard")


def cut(g,p,obj):
    g.plants.pop(p,None)
    g.roots[p] = Root(obj,species(g,p))
    g.patches.pop(p,None)
    g.cultivars.pop(p,None)


def advance(g,dt):
    botany.advance(g,dt)
    if g.patches:
        for p,patch in tuple(g.patches.items()):
            if now(g)>=patch.refill and patch.ready:
                # Keep the cycle number so a spot rolls a new stock on expiry.
                patch.ready = 0
                g.changed += 1
    if not g.roots:
        return
    speed = seasons.sapling(g.season,g.weather)
    for p,root in tuple(g.roots.items()):
        t = g.tile(*p)
        if t.obj!=-1 or t.cache>=0 or p==g.lamp_site:
            del g.roots[p]
            g.changed += 1
            continue
        stage = int(root.age*4)
        root.age = min(1.,root.age+dt*speed/(930 if root.obj==34 else 600))
        if stage!=int(root.age*4):
            g.changed += 1
        if (root.age<1 or p in g.finds or p==g.position or p in g.route
                or any(j and j.target==p for j in (g.job,g.queued))):
            continue
        t.obj = root.obj
        g.cultivars[p] = root.name
        botany.start(g,p,.32)
        del g.roots[p]
        g.patches.pop(p,None)
        g.changed += 1


def save(g):
    return dict(patches=[[x,y,asdict(v)] for (x,y),v in g.patches.items()],
                roots=[[x,y,asdict(v)] for (x,y),v in g.roots.items()],
                cultivars=[[x,y,v] for (x,y),v in g.cultivars.items()])


def rows(data,key):
    records = data.get(key,[])
    if type(records)!=list or len(records)>3600:
        raise ValueError("岛屿记录错误")
    used = set()
    for x,y,v in records:
        if any(type(k)!=int or not 0<=k<60 for k in (x,y)) or (x,y) in used:
            raise ValueError("岛屿位置错误")
        used.add((x,y))
        yield (x,y),v


def restore(g,data):
    from .habitats import SPECIES
    names = {"大榕树","野果树"}.union(*SPECIES)
    for p,v in rows(data,"patches"):
        patch = Patch(**v)
        if (len(patch.items)>(4 if g.tile(*p).obj in TREES else 5) or any(i not in LOOT for i in patch.items)
                or type(patch.cycle)!=int or not 0<patch.cycle<10**9
                or not 0<=patch.ready<=patch.refill<=now(g)+1100):
            raise ValueError("搜索记录错误")
        if patch.items:
            patch.ready = patch.refill = 0.
        patch.items = tuple(patch.items)
        g.patches[p] = patch
    for p,v in rows(data,"roots"):
        r = Root(**v)
        if r.name not in names or r.obj not in TREES or not 0<=r.age<=1:
            raise ValueError("树根记录错误")
        g.roots[p] = r
    for p,v in rows(data,"cultivars"):
        if v not in names:
            raise ValueError("树种记录错误")
        g.cultivars[p] = v
