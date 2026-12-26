"""Inland flood line, wading, swimming and fishing with both hands."""
from collections import deque
import math
from . import ecology, seasons, handfish, fishtrack

SEA, LAKE = 1, 5
MIN_POOL = 10
TREAD = .72  # treading water at the fishing spot costs less than swimming
RETURN_DELAY = 10  # four seconds of active play
RATE = {SEA:4.2, LAKE:1.2}


def flow(g):
    return (1,0,-1,-2)[g.season]+min(g.weather,1)


def basin(g):
    return {(x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col) if t.art==LAKE}


def waterline(g):
    # Only move the edge of the original pool. Never cover work or sever its inlet.
    bed = g.lake_bed
    wet = {p for p in bed if g.tile(*p).art==LAKE}
    if len(bed)<=MIN_POOL or not wet:
        return
    goal = max(MIN_POOL,len(bed)-min(len(bed)//6,(0,1,2,3)[g.season]))
    before = len(wet)
    def edge(p):
        return sum(q in wet for q in g.neighbors(*p))
    while len(wet)!=goal:
        filling = len(wet)<goal
        options = bed-wet if filling else wet
        for p in sorted(options,key=lambda q:(edge(q)*(-1 if filling else 1),q)):
            t = g.tile(*p)
            if (p==g.position or p in g.finds or p in g.roots or p==g.lamp_site
                    or p in g.animals or p in g.flowers or t.cache>=0 or t.kind or t.obj!=-1):
                continue
            if filling:
                if t.art not in (0,4) or not edge(p):
                    continue
                wet.add(p)
                t.art = LAKE
            else:
                if edge(p)==4 or any(1<=g.tile(*n).obj<=24 for n in g.neighbors(*p)):
                    continue
                todo = [next(iter(wet-{p}))]
                seen = set(todo)
                for a in todo:
                    for n in g.neighbors(*a):
                        if n in wet and n!=p and n not in seen:
                            todo.append(n)
                            seen.add(n)
                if len(seen)!=len(wet)-1:
                    continue
                wet.remove(p)
                t.art = 4
            g.patches.pop(p,None)
            g.fish_gone.pop(p,None)
            break
        else:
            break
    if len(wet)!=before:
        g.irrigate()
        g.changed += 1


def open_water(t):
    return t.seen and t.art in RATE and t.obj in (-1,0)


def bank(g,p):
    from .model import FIREPITS
    t = g.tile(*p)
    return t.seen and t.art in (0,2,4) and t.cache<0 and t.obj not in FIREPITS


def shore(g,origin,destination=None,*,with_distance=False):
    """Find connected water and a real, explored bank. No jumping over peninsulas."""
    art = g.tile(*origin).art
    todo = deque([(origin,0)])
    seen = {origin}
    while todo:
        p,steps = todo.popleft()
        for n in g.neighbors(*p):
            if n in seen:
                continue
            seen.add(n)
            t = g.tile(*n)
            if t.art==art and open_water(t):
                todo.append((n,steps+1))
            elif bank(g,n) and (destination is None or n==destination):
                yield (n,p,steps) if with_distance else (n,p)


def enter(g,p):
    from .model import Job
    if g.boating or g.swimming:
        return False
    if g.stamina<35:
        g.notify("先在岸边喘口气，体力恢复到 35 再下水。")
        return False
    if not open_water(g.tile(*p)):
        p = next((q for q in g.neighbors(*p) if open_water(g.tile(*q))),None)
    if not p:
        g.notify("请选择探明的湖面、海面，或紧挨水面的岸边。")
        return False
    # Walk to the closest known bank on the selected body.
    # Once a short approach has been found there is no need to scan a whole ocean.
    best = None
    for dry,wet in shore(g,p):
        if best is not None and math.dist(dry,g.position)>=len(best[0]):
            continue
        route = g.path(dry,known_only=True)
        if route is not None and (best is None or len(route)<len(best[0])):
            best = route,wet
            if len(route)<=1:
                break
    if best is None:
        g.notify("这边没有能抵达的入水口，沿岸再看看。")
        return False
    route,wet = best
    g.cancel()
    g._begin_task(Job("swim",wet,1.05),route)
    return True


def home(g,destination=None,forced=False):
    from .model import Job
    if not g.swimming or g.returning:
        return False
    pair = next(shore(g,g.position,destination),None)
    if not pair:
        g.notify("请选择与这片水域相连的岸边，或点「游回岸边」。")
        return False
    dry,wet = pair
    route = g.path(wet,known_only=True)
    if route is None:
        return False
    g.cancel()
    g._begin_task(Job("ashore",dry,1.05),route)
    g.returning = forced
    if forced:
        g.notify("夜深了，先游回岸边。" if g.minute>=seasons.BEDTIME else "体力只够返程了，正在游向最近的岸边。")
    return True


def finish(g,j):
    g.x,g.y = j.target
    g.swimming = g.tile(*j.target).art if j.name=="swim" else 0
    g.returning = False
    g._shore_cell = None
    g.reveal()
    g.audio_events.append("platsch.wav")
    if g.swimming:
        doused = bool(g.torch)
        g.torch = 0.
        g.journal.mark("swim")
        g.notify(("火把被水浇灭了。" if doused else "")+("海浪很费力" if g.swimming==SEA else "湖水很平静")+"。点鱼影或按 F 捞鱼，点岸边上岸。")
    else:
        g.notify("回到了岸上，体力会慢慢恢复。")


def time_to_search(g,duration):
    shore_path = next(shore(g,g.position,with_distance=True),None)
    return bool(shore_path and g.stamina>10+RATE[g.swimming]*(duration*TREAD+1.25*shore_path[2]+2))


def advance(g,dt):
    if not g.swimming:
        g.stamina = min(100.,g.stamina+5*dt)
        return
    rate = RATE[g.swimming]
    searching = g.job and g.job.name in ("inspect","search")
    effort = TREAD if handfish.active(g.job) or fishtrack.active(g.job) or searching else 1.
    g.stamina = max(0.,g.stamina-dt*rate*effort)
    if g.returning or g.job and g.job.name=="ashore":
        return
    if g.job and g.job.name=="scoop":
        return
    if g.minute<seasons.BEDTIME:
        if g.stamina>82:
            return
        if getattr(g,"_shore_cell",None)!=g.position:
            g._shore_cell = g.position
            pair = next(shore(g,g.position),None)
            g._reserve = 10+rate*(1.25*len(g.path(pair[1],known_only=True))+2) if pair else 100
        if g.stamina>g._reserve:
            return
    home(g,forced=True)


def busy(g):
    j = g.job or g.queued
    return bool(j and j.name=="scoop")


def fish(g):
    if not g.swimming:
        return []
    x,y = g.position
    result = []
    for u in range(max(0,x-3),min(60,x+4)):
        for v in range(max(0,y-3),min(60,y+4)):
            p = u,v
            if ((u+2*v+g.seed)%4 or math.dist(p,(g.x,g.y))>3.4
                    or not g.walkable(*p) or g.fish_gone.get(p,0)>ecology.now(g)):
                continue
            route = g.path(p,known_only=True)
            if route is not None and len(route)<=5:
                result.append((len(route),p))
    return [p for _,p in sorted(result)]


def scoop(g,target):
    from .model import Job
    if busy(g):
        return False
    options = fish(g)
    if not options or target and target not in options:
        g.notify("附近没看到鱼影，游近一点再试。")
        return False
    p = target or options[0]
    route = g.path(p,known_only=True)
    from . import rhythm, fishing
    job = Job("scoop",p,3.25)
    job.level = rhythm.difficulty(g,job)
    fishing.setup(g,job)
    # Reserve the whole encounter and an actual route back to dry ground.
    pair = next(shore(g,p,with_distance=True),None)
    if pair is None or g.stamina<10+RATE[g.swimming]*(1.25*(len(route)+pair[2])+job.duration*TREAD+2):
        g.notify("体力不足，先上岸休息。")
        return False
    g.cancel()
    g.search_count += 1
    g._begin_task(job,route)
    return True


def save(g):
    return dict(swimming=g.swimming,stamina=g.stamina,returning=g.returning,
                lake_bed=[[x,y,1] for x,y in sorted(g.lake_bed)],
                fish_gone=[[x,y,v] for (x,y),v in g.fish_gone.items() if v>ecology.now(g)])


def restore(g,data):
    g.stamina = data.get("stamina",100.)
    g.swimming = data.get("swimming",0)
    g.returning = data.get("returning",False)
    g.lake_bed = {p for p,_ in ecology.rows(data,"lake_bed")} or basin(g)
    for p,v in ecology.rows(data,"fish_gone"):
        if not 0<=v<=ecology.now(g)+150:
            raise ValueError("鱼群记录异常")
        g.fish_gone[p] = v
    if (not 0<=g.stamina<=100 or type(g.swimming)!=int or g.swimming not in (0,SEA,LAKE)
            or g.swimming and (g.boating or not g.walkable(*g.position) or not next(shore(g,g.position),None))):
        raise ValueError("游泳位置异常")
    j = g.job or g.queued
    if type(g.returning)!=bool or g.returning and not (j and j.name=="ashore"):
        raise ValueError("返程记录异常")
    if j and j.name in ("swim","ashore","scoop"):
        start = g.route[-1] if g.route else g.position
        if (g.boating or bool(g.swimming)!=(j.name!="swim")
                or j.name=="scoop" and j.target!=start
                or j.name!="scoop" and j.target not in g.neighbors(*start)
                or j.name=="swim" and not open_water(g.tile(*j.target))
                or j.name=="ashore" and not bank(g,j.target)):
            raise ValueError("涉水路线异常")


def draw_fish(a):
    import pygame as pg
    g = a.game
    a.fish_hits = []
    z = a.zoom
    for p,deadline in g.fish_gone.items():
        left = (deadline-ecology.now(g))/2.5
        if 0<left<=4 and math.dist(p,g.position)<3.4 and g.walkable(*p):
            wx,wy = g.world_position(*p)
            for k in range(4):
                t = (4-left+k*.29)%1
                x,y = a.to_screen(wx+10+3*math.sin(k*2+t*3),wy+3-8*t)
                pg.draw.line(a.screen,"#9ce4da",(x,y),(x+z*(1-t),y),max(1,round(z*.7)))
    for p in fish(g):
        x,y = p
        j = g.job
        clock = a.elapsed*1.6+x*7+y*13
        wx,wy = g.world_position(*p)
        side = 1 if math.cos(clock)>0 else -1
        ox = 9*math.sin(clock)
        oy = 3*math.sin(clock*2)
        # The shadow swims back up around the very same rock.
        since = (ecology.now(g)-g.fish_gone.get(p,-100))/2.5
        if 0<=since<1.15:
            from .actor import ease
            blend = ease(since,0,1.15)
            ox += (14-ox)*(1-blend)
            oy += (4-oy)*(1-blend)
            if blend<.72:
                side = -1
            for k in range(3):
                tx,ty = a.to_screen(wx+ox+3*k,wy+oy-(since*8+2*k)%9)
                pg.draw.line(a.screen,"#98dfdc",(tx,ty),(tx+z,ty))
        if j and j.name=="scoop" and j.target==p:
            u = j.elapsed/j.duration
            if j.duel:
                from . import fishing
                from .actor import ease
                start,span,tail = fishing.phases(j)
                finish = (j.elapsed-start-span)/tail
                if j.grade and finish>.1:
                    continue
                if fishtrack.active(j):
                    along = fishtrack.target(j)
                    side = 1 if along>fishtrack.target(j,j.elapsed-.055) else -1
                    aim = 6+10*(along-.5)
                elif handfish.active(j):
                    along = handfish.path(j)
                    side = 1 if along>handfish.path(j,j.elapsed-.055) else -1
                    aim = 6+9*(along-.5)
                else:
                    rush = fishing.state(j) in ('warn','run') or (finish>0 and not j.grade)
                    side = 1 if rush else -1
                    aim = 11-6*j.duel['progress']+math.sin(clock*(9 if rush else 3))*2
                ox += (aim-ox)*ease(j.elapsed,0,start)
                oy += (-2-oy)*ease(j.elapsed,0,start)
                if finish>0:
                    if j.grade:
                        ox += (5.6-ox)*ease(finish,0,.1)
                    else:
                        side = 1
                        ox += 11*ease(finish,0,.78)
                        oy += 3*math.sin(9*finish)
                        if finish>.78:
                            continue
            else:
                if u>.79 and j.grade:
                    continue
                ox,oy,side = 6+math.sin(clock)*2,-2,1
        sx,sy = a.to_screen(wx+ox,wy+oy)
        def pts(*offsets):
            return [(round(sx+dx*side*z),round(sy+dy*z)) for dx,dy in offsets]
        tail = math.sin(clock*7)*1.3
        pg.draw.polygon(a.screen,"#0b525f",pts((-5,1),(0,-1),(5,1),(1,4)))
        pg.draw.polygon(a.screen,"#d2aa68",pts((-2,0),(-7,tail-2),(-6,tail+2)))
        pg.draw.polygon(a.screen,"#84c5b4",pts((-4,0),(0,-2),(4,-1),(5,0),(1,2)))
        pg.draw.lines(a.screen,"#ffe2a3",False,pts((-2,-1),(1,-2),(4,-1)),max(1,round(z*.7)))
        pg.draw.circle(a.screen,"#133c45",pts((3,0))[0],max(1,round(z*.6)))
        hit = pg.Rect(0,0,max(22,round(z*17)),max(15,round(z*12)))
        hit.center = round(sx),round(sy)
        if not busy(g):
            a.fish_hits.append((hit,p))
