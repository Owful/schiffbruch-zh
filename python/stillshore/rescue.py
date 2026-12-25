"""A sighting, two separated shore signals and a manual reply from the beach."""
from collections import deque
import math
from . import beacon, forage

CHART, RIDGE, FIRES, HAIL, RESCUED = (n*3600 for n in (25,50,75,95,100))
ACK = 98*3600
SEPARATION = 6
BAY_RADIUS = 5
SMOKE = (147,149,forage.DRIFT,forage.REED)
SMOKE_SECONDS = 90


def has_chart(g):
    from .model import C
    return g.own(C["ROHKARTE"]) or len(g.lamp_parts)>=2 or bool(g.lamp_site)


def coastal(g,p):
    x,y = p
    return any(g.tile(x+i,y+j).art==1 for i in range(-2,3) for j in range(-2,3)
               if abs(i)+abs(j)<=2 and 0<=x+i<60 and 0<=y+j<60)


def in_bay(g,p):
    return g.bay is None or math.dist(g.bay,p)<=BAY_RADIUS


def front(g,p):
    return in_bay(g,p) and coastal(g,p)


def leading(g,fires):
    # A restored lamp can serve either end of a line of lights.
    return [p for p in fires if front(g,p) and
            (any(math.dist(p,q)>=SEPARATION for q in fires) or
             g.lamp_site and math.dist(p,g.lamp_site)>=SEPARATION)]


def relay(g,fires):
    return bool(leading(g,fires) or g.lamp_site and in_bay(g,g.lamp_site)
                and any(math.dist(g.lamp_site,q)>=SEPARATION for q in fires))


def spacing(g,p):
    shore = front(g,p)
    ends = [q for q in lights(g)[1] if q!=p and (shore or front(g,q))]
    if g.lamp_site and (shore or in_bay(g,g.lamp_site)):
        ends.append(g.lamp_site)
    if not ends:
        return "可以做前灯，后灯需相隔 6 格" if shore else "可做后灯，另需港湾里的临海前灯" if g.bay else "另需一处海边灯火"
    gap = max(math.dist(p,q) for q in ends)
    return f"间隔 {gap:.1f} 格  ·  "+("点燃后可引航" if gap>=SEPARATION else "需要相隔至少 6 格")


def send_smoke(g,p,items):
    if g.signal>=RESCUED or not g.bay or not any(i in SMOKE and n>0 for i,n in items.items()):
        return
    if p in leading(g,lights(g)[1]):
        g.smoke = SMOKE_SECONDS
        g.smoke_source = p
        g.journal.mark("smoke")
        g.audio_events.append("归岸风铃")
        g.notify("白烟越过礁石了。保持灯火，信号到 95% 后在湾内按 R 回信。")


def smoke_ready(g):
    return not g.bay or g.smoke>0 or bool(g.lamp_site and in_bay(g,g.lamp_site))


def lights(g):
    spots = []
    sos = False
    for x,col in enumerate(g.tiles):
        for y,t in enumerate(col):
            if t.obj==35 and t.fuel>0:
                spots.append((x,y))
            elif t.obj==42 and not t.unfinished:
                sos = True
    return sos,spots


def ground(g):
    """All connected ground, regardless of fog. Never marks a tile seen."""
    seen = {g.position}
    queue = deque(seen)
    while queue:
        for q in g.neighbors(*queue.popleft()):
            if q not in seen and g.walkable(*q,explored=False):
                seen.add(q)
                queue.append(q)
    return seen


def coast_frame(g):
    # The centre belongs to the island, not to the visible patch or camp.
    # Lakes, campsites and seasons must not move the boundaries between coasts.
    if not hasattr(g,"_coast_frame"):
        pts = [(x-y,x+y) for x,col in enumerate(g.tiles) for y,t in enumerate(col) if t.art!=1]
        g._coast_frame = tuple((min(v)+max(v))/2 for v in zip(*pts)) or (0.,60.)
    return g._coast_frame


def bearing(g,p):
    a,b = coast_frame(g)
    u,v = p[0]-p[1]-a,p[0]+p[1]-b
    k = (0 if u>=0 else 2) if abs(u)>=abs(v) else (1 if v>=0 else 3)
    return k,max(abs(u),abs(v)),min(abs(u),abs(v))


def ridges(g):
    """Many viewpoints on each outer slope. Only use terrain reachable on foot."""
    old = getattr(g,"_ridges",None)
    if old and old[0]==(g.next_fire,g.day) and g.position in old[1]:
        return old[2]
    land = ground(g)
    parts = [[] for _ in range(4)]
    for p in land:
        k,r,s = bearing(g,p)
        parts[k].append((p,r,s))
    result = []
    for side in parts:
        extent = max((r for p,r,s in side),default=0)
        outer = {p for p,r,s in side if r>=extent*.48 and s<=r*.70}
        if len(outer)<8:
            outer = {p for p,r,s in side if r>=extent*.40}
        levels = sorted((metres(g,p) for p in outer),reverse=True)
        if len(levels)>7 and levels[7]<8:
            outer.update(p for p,r,s in side if r>=extent*.38 and s<=r*.80)
            levels = sorted((metres(g,p) for p in outer),reverse=True)
        # Low islands still offer a choice of slopes rather than a single peak.
        threshold = 0
        if levels:
            low_slope = min(10,levels[min(7,len(levels)-1)])
            threshold = min(20,max(levels[len(levels)//4],low_slope))
        result.append((outer,threshold))
    g._ridges = (g.next_fire,g.day),land,result
    return result


def bay_site(g):
    from .cinematics import approaches
    land = ground(g)
    docks = [q for q in sorted(land) if next(approaches(g,q),None)]
    if not docks:
        return None
    build = {q for q in land if g.tile(*q).kind==0 and g.tile(*q).obj==-1 and q not in g.finds}
    def rank(p):
        beach = sum(1 for q in docks if math.dist(p,q)<=4 and q in build)
        return (beach>=4,min(7,beach),min(20,math.dist(g.intro_wreck,p)),p)
    return max(docks,key=rank)


def can_revisit(g):
    from .model import C
    return (g.surveyed and g.bay is not None and len(g.observations)<VIEWS
            and g.signal<HAIL and has_chart(g) and g.own(C["ROHFERNROHR"]))


def destination(g):
    return None if g.rechart else g.bay


def course(g):
    p = destination(g)
    if not p:
        return ""
    distance = math.dist(p,g.position)
    return "就在脚下" if distance<1 else f"{beacon.bearing(g.position,p)}约 {math.ceil(distance)} 格"


def metres(g,p):
    return math.floor(g.elevation(*p)*10+.5)


def can_watch(g,p):
    from .model import C
    if g.surveyed and not g.rechart:
        return '已经记下航向'
    if not (g.own(C["ROHFERNROHR"]) and has_chart(g)):
        return '先找望远镜和航线线索'
    if g.swimming or g.boating:
        return '先回到岛上'
    k,_,_ = bearing(g,p)
    if any(bearing(g,q)[0]==k for q in g.observations):
        return '这片海已记下，去岛的另一面看看'
    outer,threshold = ridges(g)[k]
    if not g.walkable(*p) or p not in outer:
        return '这里望不远，沿山脊往海边走'
    if metres(g,p)<threshold:
        return '这儿太低，找附近更高的坡地'
    return ''


# The chart records what the player actually saw, never an unexplored goal.
NOTES = ("浪头总在同一处碎开，下面藏着礁石。",
         "退潮了。水下露出一排黑色的石脊。",
         "远处也有白浪，原来有两道礁脊。",
         "两排浪之间留着一道深水，船能进来！")
CAPS = (RIDGE,56*3600,62*3600,68*3600)
VIEWS = len(NOTES)


def watch(g,j):
    reason = can_watch(g,j.target)
    if reason or g.position!=j.target:
        g.notify(reason or "到了高处才能看清。")
        return
    last = len(g.observations)==VIEWS-1
    if last and not g.surveyed:
        g.bay = bay_site(g)
        if g.bay is None:
            g.notify("没有看到畅通航道，换个位置或移开岸边的船。")
            return
    g.reveal(4)
    g.audio_events.append('归岸风铃')
    g.observations.append(g.position)
    g.sighting = g.observations[0]
    n = len(g.observations)
    if not last:
        g.journal.mark("sighting")
        g.notify(f"辨礁 {n}/{VIEWS}  ·  {NOTES[n-1]}换一面海岸再看。")
        return
    g.surveyed = True
    g.rechart = False
    g.journal.mark("bay")
    g.notify("四面海岸都看过了。水道就在两排浪之间，接船湾已记在海图上。")


def advance(g,dt,sos,fires):
    from .model import C
    if g.smoke:
        g.smoke = max(0.,g.smoke-dt) if g.smoke_source in leading(g,fires) else 0.
        if not g.smoke:
            g.smoke_source = None
            if not smoke_ready(g):
                g.notify("白烟散了。信号还在，往海湾前灯添些棕叶或藤蔓。")
    if (not sos or not fires or not g.own(C["ROHFERNROHR"]) or g.boating or g.swimming
            or g.state!='play' or g.signal>=HAIL):
        return
    # A completed leg stays logged. The two lights are live bearings and must
    # stay lit through the reply. Older saves keep every earned percentage.
    cap = HAIL if g.surveyed and not g.rechart else CAPS[len(g.observations)] if has_chart(g) else CHART
    if cap==HAIL and not relay(g,fires):
        cap = FIRES
    elif cap==HAIL and not smoke_ready(g):
        cap = 85*3600
    if g.signal>=cap:
        return
    boost = (1.25 if g.own(forage.CHIME) else 1)*(1+beacon.BONUS if g.lamp_site else 1)
    old = g.signal
    g.signal = min(cap,old+dt*2500*boost*(1,.65,.3)[g.weather])
    if g.signal==cap:
        g.audio_events.append("归岸风铃")
        g.notify({CHART:"还不知道船从哪来。去另一艘沉船找图，或找两页交班簿。",
                  RIDGE:"带望远镜去临海的山脊。按 R 举镜辨礁。",
                  **dict.fromkeys(CAPS[1:],"这面海岸已经记下，换个山头看看别处的浪。"),
                  FIRES:"两处灯火相隔至少 6 格，前灯要临海。按 R 查看选址。",
                  85*3600:"船还看不清。往海湾前灯添棕叶或藤蔓，升起白烟。",
                  HAIL:"海面上有船灯在闪！到接船湾按 R 回信。" if g.bay else "到海边按 R 回信。"}[cap])


def missing(g):
    from .model import C
    if g.signal>=RESCUED:
        return ""
    if g.state!="play" or g.boating or g.swimming:
        return "先回到岸上"
    if not g.own(C["ROHFERNROHR"]):
        return "还缺望远镜"
    if not g.surveyed:
        return "先查看航线并登高观测"
    if g.signal<HAIL:
        return "信号达到 95% 后再应答"
    sos,fires = lights(g)
    if not sos:
        return '求救标记需要修复'
    if not relay(g,fires):
        return "引航火已熄，重新点燃"
    if not smoke_ready(g):
        return "往湾内前灯添棕叶或藤蔓"
    if not in_bay(g,g.position):
        return "到接船湾回信 · "+course(g)
    if not coastal(g,g.position):
        return "走到离海两格内的岸边"
    return ""


def objective(g):
    if g.signal>=RESCUED:
        return "信号收到，前往开阔海岸"
    sos,fires = lights(g)
    if not sos:
        return "用十块石头建造求救标记"
    if not has_chart(g) and not g.surveyed:
        return "打捞藏宝图或找两页交班簿"
    if not g.surveyed or g.rechart:
        if not can_watch(g,g.position):
            return "在这里按 R 观测航线"
        return f"辨礁 {len(g.observations)}/{VIEWS} · "+("换一面海岸登高" if g.observations else "找临海的高地")
    if not fires:
        if g.lamp_site and in_bay(g,g.lamp_site):
            return "在岸灯 6 格外点一堆火"
        return "湾内点前灯 · "+course(g) if g.bay else "点燃篝火，升起第一缕烟"
    if not relay(g,fires):
        if not any(front(g,p) for p in fires) and not (g.lamp_site and in_bay(g,g.lamp_site)):
            return "湾内点前灯 · "+course(g) if g.bay else "在离海两格内点一堆火"
        return "再点一堆火，间距至少 6 格"
    if not smoke_ready(g):
        return "给湾内前灯添棕叶或藤蔓" if g.signal>=85*3600 else "保持双火，85% 时升烟"
    if g.signal<HAIL:
        return "保持两处火光，留意船灯"
    return missing(g) or ("船已转向，按 R 引它进湾" if acknowledged(g) else "船灯在闪！按 R 回信")


def acknowledged(g):
    # Signal cannot creep past HAIL on its own. Saving 98% saves the first reply.
    return g.bay is not None and g.signal>=ACK


def code(g):
    # Keep both kinds of flash in each call, even after saving between calls.
    second = acknowledged(g)
    count = 5 if second else 4
    seed = g.seed*7+g.bay[0]+g.bay[1]*13 if second else g.seed
    n = 1+seed%((1<<count)-2)
    return tuple((n>>bit)&1 for bit in range(count))


def reply(g,answer):
    if g.signal>=RESCUED or missing(g) or tuple(answer)!=code(g):
        return False
    if g.bay and not acknowledged(g):
        g.signal = ACK
        g.journal.mark("reply")
        g.notify("那船转向了！还有一串灯号，得把它引进湾里。")
        return True
    g.signal = RESCUED
    g.smoke,g.smoke_source = 0.,None
    g.audio_events.append("归岸风铃")
    g.notify("船头转过来了。这次，它看见我了。")
    return True


def restore(g,data):
    g.surveyed = data.get('surveyed',g.signal>RIDGE)
    for field in ('sighting','bay','smoke_source'):
        value = data.get(field)
        if value is not None:
            if not isinstance(value,list) or len(value)!=2 or any(type(i)!=int or not 0<=i<60 for i in value):
                raise ValueError("航线位置错误")
            setattr(g,field,tuple(value))
    records = data.get("observations",[list(g.sighting)] if g.sighting and not g.surveyed else [])
    if not isinstance(records,list) or len(records)>VIEWS or (not g.surveyed and len(records)==VIEWS):
        raise ValueError("辨礁记录错误")
    g.observations = []
    for p in records:
        if not isinstance(p,list) or len(p)!=2 or any(type(v)!=int or not 0<=v<60 for v in p):
            raise ValueError("观测位置错误")
        if any(bearing(g,p)[0]==bearing(g,q)[0] for q in g.observations):
            raise ValueError("重复的观测海岸")
        g.observations.append(tuple(p))
    g.sighting = g.observations[0] if records else g.sighting
    g.rechart = data.get("rechart",False)
    if type(g.rechart)!=bool or (g.rechart and not can_revisit(g)):
        raise ValueError("重新勘测的记录错误")
    g.smoke = data.get("smoke",0.)
    if not 0<=g.smoke<=SMOKE_SECONDS or (g.bay and not g.surveyed) or bool(g.smoke)!=bool(g.smoke_source):
        raise ValueError("引航记录错误")
    if type(g.surveyed)!=bool:
        raise ValueError("航线记录错误")
