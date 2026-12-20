"""Wild animals keep the same home and position across cameras and saves."""
from collections import deque
from dataclasses import dataclass
import math
from random import Random

from . import forage as f
from . import seasons
from .timing import catch_impact

NET = {"沙蟹": f.CRAB_NET, "蜻蜓": f.BUG_NET, "粉蝶": f.BUG_NET}
NOTES = {"沙蟹": "绕着石头追了半天，才发现我也在横着走。沙蟹老师，承让了。",
         "蜻蜓": "蜻蜓在指尖停了半拍。松开手，它又去给溪水缝亮闪闪的针脚了。",
         "粉蝶": "刚放走的粉蝶又落回我袖口。看来今天这件衣服，怪像朵花的。"}
HAND_REACH = .62
NET_REACH = 1.65
ALERT = {"沙蟹":1.94, "蜻蜓":2.33, "粉蝶":2.12}
SPEED = {"沙蟹":4.75, "蜻蜓":6.15, "粉蝶":4.45}


@dataclass
class Animal:
    name: str
    x: float
    y: float
    goal: tuple
    burst: float = 0.
    rest: float = 0.
    until: int = 0
    origin: tuple | None = None
    stride: int = 0
    progress: float = 0.
    lift: float = 0.

    @property
    def radius(self):
        return 3 if self.name == "沙蟹" else 4

    @property
    def point(self):
        return round(self.x), round(self.y)

    def visible(self, g):
        return (self.until <= g.day and (self.name=="沙蟹" or
                (not g.weather and g.season!=seasons.WINTER and not seasons.bloom(g)))
                and g.tile(*self.point).seen)

    def opacity(self, g):
        if not self.visible(g):
            return 0
        if self.origin and self.progress<1:
            if not g.tile(*self.goal).seen:
                return max(0.,1.-2*self.progress)
            if not g.tile(*self.origin).seen:
                return max(0.,2*self.progress-1)
        if self.name!="沙蟹":
            return seasons.rise(seasons.YEAR[g.season].sunset-g.minute,0,18)
        return 1.

    def distance(self, g):
        return math.hypot(self.x-g.x, self.y-g.y)

    def reach(self, g):
        return NET_REACH if g.own(NET[self.name]) else HAND_REACH

    def resting(self):
        return not self.burst and self.rest>0 and self.lift<.40 and (self.x,self.y)==self.goal


def suitable(t, name):
    if t.cache >= 0 or t.art not in (0,2,4):
        return False
    if name=="沙蟹":
        return t.obj == -1 and (t.art == 2 or t.height == 0)
    return t.obj == -1 or 1 <= t.obj <= 24


def neighbors(g,home,a,cell):
    return [p for p in g.neighbors(*cell) if math.dist(p,home)<=a.radius
            and suitable(g.tile(*p),a.name)]


def return_step(g,home,a):
    # A beach may wrap around a rock. Follow the inlet rather than cutting
    # through open water, even when the first step goes away from home.
    queue = deque([(a.goal,a.goal)])
    seen = {a.goal}
    while queue:
        cell,first = queue.popleft()
        if cell==home:
            return first
        for p in neighbors(g,home,a,cell):
            if p not in seen:
                seen.add(p)
                queue.append((p,p if cell==a.goal else first))
    return a.goal


def populate(g):
    from . import habitats as h
    rng = Random(g.seed ^ 0x1A7D)
    sites = {h.BEACH: [], h.MARSH: [], h.MEADOW: []}
    for x, col in enumerate(g.tiles):
        for y, t in enumerate(col):
            if t.art in (0,2,4) and t.obj == -1 and t.cache < 0 and (x,y) not in g.finds:
                zone = h.zone(g.seed,x,y,t)
                if zone in sites:
                    sites[zone].append((x,y))
    for zone,name,limit in ((h.BEACH,"沙蟹",9), (h.MARSH,"蜻蜓",7), (h.MEADOW,"粉蝶",6)):
        pool = sites[zone]
        rng.shuffle(pool)
        for home in pool:
            if any(math.dist(home,p) < 4 for p in g.animals):
                continue
            if not any(suitable(g.tile(*p),name) for p in g.neighbors(*home)):
                continue
            g.animals[home] = Animal(name,*home,home)
            limit -= 1
            if not limit:
                break


def restore(g, data):
    if "animals" not in data:
        populate(g)
        return
    rows = data["animals"]
    if not isinstance(rows, list) or len(rows) > 64:
        raise ValueError("动物记录过多")
    for x,y,values in rows:
        home = x,y
        a = Animal(**values)
        a.goal = tuple(a.goal)
        if a.origin is not None:
            a.origin = tuple(a.origin)
            if (len(a.origin)!=2 or not all(type(k) is int and 0<=k<60 for k in a.origin)
                    or math.dist(a.origin,a.goal)>1.42 or math.dist(a.origin,home)>a.radius):
                raise ValueError("动物移动路径无效")
        if (home in g.animals or a.name not in NET or len(a.goal) != 2
                or any(type(i) is not int or not 0 <= i < 60 for i in home + a.goal)
                or not (0 <= a.x <= 59 and 0 <= a.y <= 59 and 0 <= a.burst <= 1 and 0 <= a.rest <= 8)
                or not (type(a.until) is int and 0 <= a.until <= g.day+2)
                or max(math.dist(home, (a.x,a.y)), math.dist(home,a.goal)) > a.radius+.001
                or not (0<=a.progress<=1 and 0<=a.lift<=1 and type(a.stride) is int)
                or math.dist(a.goal,(a.x,a.y)) > 1.42):
            raise ValueError("动物活动记录无效")
        g.animals[home] = a
    counts = data.get("catches", {})
    if not isinstance(counts,dict) or any(k not in NET or type(n) is not int or n<0 for k,n in counts.items()):
        raise ValueError("捕捉手记无效")
    g.catches = counts


def escape(g,home,a):
    cell = a.goal
    options = neighbors(g,home,a,cell)
    # A diagonal beach often has sea on one side. A crab rounds the dry
    # side of that corner. Insects use diagonals with two clear sides.
    x,y = cell
    for dx in (-1,1):
        for dy in (-1,1):
            p = x+dx,y+dy
            sides = int((x+dx,y) in options)+int((x,y+dy) in options)
            if not sides or math.dist(p,home)>a.radius:
                continue
            t = g.tile(*p)
            if suitable(t,a.name) and (t.art==2 if a.name=="沙蟹" else sides==2):
                options.append(p)
    if not options:
        return cell
    def score(p):
        x,y = p
        # A small preference for following the previous heading avoids
        # jitter on tied distances. At the boundary turn along the rim.
        d = (math.dist(p,(g.x,g.y))-a.distance(g))/math.dist(cell,p)
        heading = 0
        if a.origin:
            heading = ((cell[0]-a.origin[0])*(x-cell[0])+(cell[1]-a.origin[1])*(y-cell[1]))
        turn = math.sin(3.5*x+2.57*y+g.seed+a.stride)
        side = (.33 if a.name=="粉蝶" else .16)*turn if a.stride else 0.
        cover = .78 if g.tile(*p).seen and a.visible(g) else 0.
        beach = .53 if a.name=="沙蟹" and g.tile(*p).art==2 else 0.
        return d+.16*heading+side+cover+beach-(.75 if p==a.origin else 0.)
    dest = max(options,key=score)
    return dest if math.dist(dest,(g.x,g.y)) >= a.distance(g)-.35 else cell


def move(g,home,a,dt):
    if dt<=0 or a.until>g.day or (a.name!="沙蟹" and
            (g.weather or g.season==seasons.WINTER or seasons.bloom(g))):
        return
    if not a.visible(g) and home==a.goal and (a.x,a.y)==home:
        return
    a.until = 0
    distance = a.distance(g)
    a.rest = max(0.,a.rest-dt)
    if a.burst:
        # Finish the last stride at escape speed before settling down.
        a.burst = max(0. if (a.x,a.y)==a.goal else .001,a.burst-dt)
        if not a.burst:
            a.rest = .68+.32*abs(math.sin(home[0]+a.stride*1.62))
    quiet = g.sneaking and not g.boating
    # Alert individuals notice nearby footsteps sooner. Their sensitivity is
    # stable across a reload, and no dice are rolled when the net lands.
    sensitivity = .54+.13*math.sin(g.seed*.41+home[0]*1.3+home[1]*2.7)
    trigger = ALERT[a.name]*(sensitivity if quiet else 1)
    if distance < trigger and not a.rest and not a.burst:
        a.burst = {"沙蟹":.54, "蜻蜓":.50, "粉蝶":.71}[a.name]
    a.lift = min(1.,a.lift+dt*6) if a.burst else max(0.,a.lift-dt*2.8)
    if (a.x,a.y)==a.goal:
        if a.burst:
            goal = escape(g,home,a)
            if goal==a.goal:
                a.burst,a.rest = 0.,.52
                return
        else:
            if home==a.goal or a.rest or distance < 3.35 or math.dist(home,(g.x,g.y)) < 3:
                return
            goal = return_step(g,home,a)
            if goal==a.goal:
                a.rest=1.8
                return
        a.origin,a.goal = a.goal,goal
        a.stride += 1
        a.progress = 0.
    if a.origin is None:  # .12 saves could be halfway through a step
        a.origin = tuple(k if v==k else k+(1 if v>k else -1)
                         for v,k in zip((a.x,a.y),a.goal))
        a.progress = math.dist((a.x,a.y),a.origin)
    speed = SPEED[a.name] if a.burst else 1.48
    dx,dy = a.goal[0]-a.origin[0],a.goal[1]-a.origin[1]
    a.progress = min(1.,a.progress+dt*speed/max(1.,math.hypot(dx,dy)))
    u = a.progress
    if u>=1:
        a.x,a.y = a.goal
        return
    # Slow in and out of each dart. Fluttering butterflies arc more than
    # dragonflies. Lateral excursions taper to zero at each landing.
    u += (.35 if a.name=="沙蟹" else .56)*u*(1-u)*(2*u-1)
    bend = {"沙蟹":.026,"蜻蜓":.08,"粉蝶":.22}[a.name]
    arc = math.sin(math.pi*u)*bend*(1 if a.stride%2 else -1)
    if a.name=="沙蟹" and dx and dy:
        across = a.goal[0],a.origin[1]
        clear = math.dist(across,home)<=a.radius and suitable(g.tile(*across),a.name)
        arc = (-.15 if clear else .15)*dx*dy*math.sin(math.pi*u)
    x,y = a.origin[0]+dx*u-dy*arc, a.origin[1]+dy*u+dx*arc
    if math.dist((x,y),home)>a.radius or not (0<=x<=59 and 0<=y<=59):
        x,y = a.origin[0]+dx*u,a.origin[1]+dy*u
    a.x,a.y = x,y


def aim(g,job):
    # Commit to a particular spot, even when the animal changes course.
    a = g.animals[job.target]
    job.aim = (a.x,a.y)
    if a.distance(g)>a.reach(g)+.05 or not a.visible(g):
        job.hit = False


def advance(g,dt):
    job = g.job if g.job and g.job.name=="catch" else None
    if job and job.aim is None:
        aim(g,job)
    for home,a in g.animals.items():
        if not job or job.target!=home:
            move(g,home,a,dt)
            continue
        if job.hit:
            continue
        impact = catch_impact(job)-job.elapsed
        if job.hit is None and impact<=dt:
            move(g,home,a,max(0.,impact))
            spread = .42 if job.product==NET[a.name] else .20
            job.hit = (a.visible(g) and a.distance(g)<=a.reach(g)+.06
                       and (a.name=="沙蟹" or a.lift<.40)
                       and math.dist(job.aim,(a.x,a.y))<=spread)
            if not job.hit:
                move(g,home,a,dt-max(0.,impact))
        else:
            move(g,home,a,dt)
    if g.queued and g.queued.name=="catch":
        a = g.animals[g.queued.target]
        dest = g.route[-1] if g.route else g.position
        if not a.visible(g) or (a.distance(g)>a.reach(g)+.4 and math.dist(a.point,dest)>1.8):
            g.cancel()
            g.notify("它跑开了。按住 Shift 轻步靠近，趁它歇脚时按 F。")
        elif a.distance(g)<=a.reach(g):
            g.route.clear()


def closest(g):
    if g.boating or g.swimming:
        return None
    return min((p for p,a in g.animals.items() if a.opacity(g)>.25 and a.distance(g)<=NET_REACH),
               key=lambda p:g.animals[p].distance(g), default=None)


def request(g,home):
    from .model import Job
    if g.swimming or g.state!="play" or g.minute>=seasons.BEDTIME:
        return False
    if g.job and g.job.name=="catch":
        return False
    a = g.animals.get(home)
    if not a or not a.visible(g) or g.boating:
        g.notify("靠近沙蟹、蜻蜓或粉蝶，按 F 捕捉。")
        return False
    route = []
    if a.distance(g) > a.reach(g):
        route = g.path(a.point,known_only=True)
        if route is None or len(route)>6:
            g.notify("先走近一点，再试着捕捉。")
            return False
        if not route and g.position==a.point:
            route = [a.point]
    g.cancel()
    net = NET[a.name] if g.own(NET[a.name]) else -1
    job = Job("catch",home,.68 if net != -1 else .72,net)
    if route:
        g.route,g.queued = route,job
    else:
        g.job = job
        aim(g,job)
    return True


def finish(g,job):
    a = g.animals[job.target]
    if not job.hit or not a.visible(g):
        g.notify("扑空了！按住 Shift 轻步靠近，等"+a.name+"停下再按 F。" if g.own(NET[a.name]) else
                 a.name+"溜走了！等它停下，或到「野外手工」做"+f.NAMES[NET[a.name]]+"。")
        return
    a.until = g.day+2
    a.x,a.y = a.goal = job.target
    a.rest = a.burst = 0.
    a.origin = None
    a.progress = a.lift = 0.
    g.catches[a.name] = g.catches.get(a.name,0)+1
    g.journal.mark("catch"+a.name)
    if a.name=="沙蟹":
        g.gain(f.CRAB,1)
        g.notify("捉到沙蟹 ×1。可以在篝火旁做烤沙蟹。")
    else:
        g.notify(f"观察后放飞了{a.name}，手记已记录 {g.catches[a.name]} 次。")
