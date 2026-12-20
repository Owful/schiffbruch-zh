"""Seeded plant communities. The same climate field drives trees and ground art."""
import math
from functools import lru_cache
from random import Random

from .model import LAKE

BEACH, MARSH, FOREST, MEADOW, ROCK, DRY, GROVE = range(7)
NAMES = ("潮汐滩", "溪畔湿地", "雨林", "花草甸", "岩岭", "干草坡", "幽林")
DENSITY = (.21, .19, .43, .065, .13, .09, .34)
SPECIES = (
    ("椰树", "椰树", "芭蕉", "海桐"),
    ("水杉", "芭蕉", "榕树", "水杉"),
    ("榕树", "芭蕉", "阔叶树", "榕树"),
    ("阔叶树", "蓝花楹", "海桐", "阔叶树"),
    ("山松", "风剪松", "山松", "山松"),
    ("风剪松", "枯木", "金合欢", "金合欢"),
    ("蓝花楹", "榕树", "蓝花楹", "阔叶树"),
)


@lru_cache(maxsize=12)
def climate(seed):
    rng = Random(seed ^ 0x4E4154)
    return rng.random()*6.28, rng.random()*6.28, rng.uniform(-.38, .38)


@lru_cache(maxsize=16384)
def patch(seed, x, y):
    a, b, humidity = climate(seed)
    # Broad bands cross the contour lines. Smaller folds break up their edges.
    wet = (math.sin(.27*x+.17*y+a) + .77*math.cos(.37*y-.13*x+b)
           + .4*math.sin(.62*x-.34*y+b) + humidity)
    sun = math.sin(.19*y+.29*x+b) + .63*math.cos(.57*y-.24*x+a)
    return wet, sun


def zone(seed, x, y, tile, *, ignore_pipes=False):
    if tile.art == 2:
        return BEACH
    if (tile.art == 4 and not ignore_pipes) or tile.art == LAKE or 1 <= tile.obj <= 24:
        return MARSH
    if tile.height == 0:
        return BEACH
    wet, sun = patch(seed, x, y)
    if tile.height >= 3 or tile.height == 2 and tile.kind and sun > -.65:
        return ROCK
    if wet < -.7 and sun > -.45:
        return DRY
    if wet > 1.12 and sun < -.14:
        return GROVE
    if wet > .08:
        return FOREST
    return MEADOW


def species(habitat, obj):
    return SPECIES[habitat][obj-25]


def tree_name(game,x,y,obj=None):
    if (x,y) in game.cultivars:
        return game.cultivars[x,y]
    if (x,y) in game.roots:
        return game.roots[x,y].name
    # An irrigation pipe can transform the grass, never a mature tree.
    t = game.tile(x,y)
    piped = t.art == 4 and not any(
        n.art == LAKE or 1 <= n.obj <= 24
        for col in game.tiles[max(0,x-1):x+2] for n in col[max(0,y-1):y+2])
    name = species(zone(game.seed,x,y,t,ignore_pipes=piped),t.obj if obj is None else obj)
    if name=="阔叶树" and (game.seed+x*7+y*11)%3:
        return "野果树"
    return name


def adjacent_zones(game,x,y,region):
    edges = []
    for p in ((x-1,y),(x,y-1),(x+1,y),(x,y+1)):
        if not all(0 <= k < 60 for k in p):
            edges.append(region)
            continue
        t = game.tile(*p)
        edges.append(zone(game.seed,*p,t) if t.seen and t.art in (0,4) else region)
    return tuple(edges)


def grow_lake(game):
    """Expand a level bend into a pool without moving the stream or its outlet."""
    if game.seed % 4 == 3:
        return
    rng = Random(game.seed ^ 0x4C414B45)
    sites = set()
    for p in game.river[1:-2]:
        t = game.tile(*p)
        if t.kind:
            continue
        for q in game.neighbors(*p):
            u = game.tile(*q)
            if u.height == t.height and not u.kind and u.obj == -1 and u.art in (0, 4):
                sites.add(q)
    if not sites:
        return
    radius = rng.uniform(2.25, 3.75)
    choices = []
    for x, y in sorted(sites):
        level = game.tile(x, y).height
        # Keep two dry cells between the lake and the beach, and a continuous
        # inlet on the same flat terrace. The flood cannot jump across a ridge.
        pool, todo = set(), [(x, y)]
        while todo:
            u, v = todo.pop()
            t = game.tile(u, v)
            if (u, v) in pool or t.kind or t.height != level or t.obj != -1 or t.art not in (0, 4):
                continue
            r = radius + .46*math.sin(1.2*u+v*.9) + .24*math.cos(u-v)
            if math.hypot(x-u, (y-v)*1.1) > r:
                continue
            if any(game.tile(*n).height < level for n in game.neighbors(u, v)):
                continue
            pool.add((u, v))
            todo.extend(game.neighbors(u, v))
        if (x, y) in pool and len(pool) >= 10:
            choices.append((len(pool) + rng.uniform(0, 5), pool))
    if choices:
        for p in max(choices, key=lambda a: a[0])[1]:
            game.tile(*p).art = LAKE
        game.irrigate()
