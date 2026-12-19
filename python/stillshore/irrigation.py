"""Soil is watered by connected fresh water, on the terrace it flows through."""
from collections import deque
import math

from .model import LAKE


def irrigate(game):
    sources = set()
    for x,col in enumerate(game.tiles):
        for y,t in enumerate(col):
            if t.art == 4:
                t.art = 0
            if t.obj == 41 and not t.unfinished:
                t.phase = 0
            if t.art == LAKE or 1 <= t.obj <= 24:
                sources.add((x,y))

    # An unconnected section of pipe is not a spring.
    queue = deque(sources)
    while queue:
        p = queue.popleft()
        for q in game.neighbors(*p):
            t = game.tile(*q)
            if q not in sources and t.obj==41 and not t.unfinished:
                t.phase = 1
                sources.add(q)
                queue.append(q)

    # Propagate only across shared edges. A slope can be damp at its foot,
    # but cannot transfer moisture to the terrace on the other side.
    queue = deque((p,0) for p in sorted(sources))
    seen = set(sources)
    phase = (game.seed%937)*.073
    while queue:
        p,depth = queue.popleft()
        t = game.tile(*p)
        if t.art==0:
            t.art = 4
        if depth>0 and (depth>=3 or t.kind):
            continue
        for q in game.neighbors(*p):
            if q in seen:
                continue
            bank = game.tile(*q)
            if bank.art!=0 or bank.height!=t.height:
                continue
            if depth:
                x,y = q
                # Broad patches rather than individual rolls. A second row
                # widens into a floodplain where the valley stays level.
                low = math.sin(.44*x-.26*y+phase)+.72*math.sin(.31*y+.22*x-phase)
                if bank.kind or low < (-.92 if depth==1 else .82):
                    continue
            seen.add(q)
            queue.append((q,depth+1))
    # A single dryland square touching water between two slopes looks like
    # a misplaced garden. Keep existing farms and deliberately piped plots.
    flats = {p for p in seen-sources if not game.tile(*p).kind}
    for p in flats:
        t = game.tile(*p)
        if t.obj==38 or any(q in flats or game.tile(*q).art==LAKE
                            or game.tile(*q).obj==41 and q in sources for q in game.neighbors(*p)):
            continue
        t.art = 0
    game.changed += 1


def reserve_bank(game):
    """Leave room for a small garden on a new island, keeping old camps intact."""
    from .model import TIMBER
    cells = {(x,y) for x,col in enumerate(game.tiles) for y,t in enumerate(col)
             if t.art==4 and not t.kind and t.cache<0 and t.obj in (-1,*TIMBER,29)}
    best = []
    for start in sorted(cells):
        if not any(game.freshwater(game.tile(*q)) for q in game.neighbors(*start)):
            continue
        patch = [start]
        while len(patch)<6:
            edge = {q for p in patch for q in game.neighbors(*p) if q in cells and q not in patch}
            if not edge:
                break
            def cost(q):
                return (game.tile(*q).obj!=-1, -sum(n in patch for n in game.neighbors(*q)),
                        math.dist(start,q),q)
            patch.append(min(edge,key=cost))
        score = (len(patch),sum(game.tile(*q).obj==-1 for q in patch))
        if not best or score>best_score:
            best,best_score = patch,score
            if score==(6,6):
                break
    if len(best)<4:
        return set()
    for p in best:
        game.tile(*p).obj = -1
    return set(best[:4])
