"""Follow a visible shoal with open hands, then close around the fish on a tap."""
import math

READY, TAIL = .95, 1.2
STYLES = ("折返", "缓游", "快尾", "巡游")


def active(j):
    return j is not None and j.name=="scoop" and "palm" in j.duel


def setup(g,j):
    # The same pool has the same crossings, even after a miss or a reload.
    x,y = j.target
    j.duel = dict(seed=g.seed*17+x*19+y*7, palm=.5, aim=.5, progress=0.,
                  grip=0., miss=-1., broken=False)
    j.duration = READY+span(j)+TAIL


def span(j):
    return 12.5 if j.level==3 else 11.5


def phases(j):
    # A successful squeeze cuts straight to the lift.
    return READY,end(j)-READY,TAIL


def end(j):
    return round(j.duration-TAIL,10)


def radius(j):
    return .121 if j.level==3 else .139


def path(j,at=None):
    t = max(0.,min(end(j),j.elapsed if at is None else at)-READY)
    style = j.duel["seed"]%4
    # Smooth turns and two broad crossings before the earliest possible catch.
    u = t*math.tau/(4.05 if j.level==3 else 4.8)
    u += (.22*math.sin(u*2),.26*math.cos(u),.14*math.sin(3*u),-.22*math.cos(2*u))[style]
    sign = 1 if j.duel["seed"]%8<4 else -1
    return .5+sign*.398*math.cos(u)


def distance(j,at=None):
    return abs(path(j,at)-j.duel["palm"])/radius(j)


def mode(j):
    if j.grade or j.elapsed>=end(j):
        return "done"
    if j.elapsed<READY:
        return "ready"
    if j.elapsed-j.duel["miss"]<.52:
        return "miss"
    if distance(j)>1:
        return "follow"
    if j.duel["progress"]<1:
        return "steady"
    return "gold" if distance(j)<=.53 else "close"


def steer(j,axis,dt):
    if axis and mode(j)!='done':
        j.duel["aim"] = max(0.,min(1.,j.duel["palm"]+axis*dt*(.83 if j.level==3 else .69)))


def tick(g,j,dt):
    d = j.duel
    if j.grade:
        return
    before = d["progress"]
    t = j.elapsed-dt
    # Sample the same curve as the drawing. Time outside the hands earns
    # nothing but never cancels previously earned contact.
    limit = min(j.elapsed,end(j))
    while t<limit-1e-10:
        step = min(1/90,limit-t)
        u = t+step/2
        delta = d["aim"]-d["palm"]
        d["palm"] += max(-1.6*step,min(1.6*step,delta))
        if u>=READY and u-d["miss"]>=.52 and distance(j,u)<=1.:
            d["progress"] = min(1.,d["progress"]+step/(6.75 if j.level==3 else 6.25))
        t += step
    d["grip"] = .55*d["progress"]+.42*max(0.,1-abs(j.elapsed-d["miss"]-.14)/.32)
    if before<1<=d["progress"]:
        g.audio_events.append("field_gather_water_1.wav")
    if j.elapsed-dt<end(j)<=j.elapsed:
        g.audio_events.append("splash.ogg")


def tap(g,j):
    state = mode(j)
    if state in ("ready","done","miss"):
        return
    if state in ("gold","close"):
        j.grade = 2 if state=="gold" else 1
        j.duration = j.elapsed+TAIL
        g.audio_events.append("field_scoop.wav")
    else:
        j.duel["miss"] = j.elapsed
        g.audio_events.append("field_gather_water_0.wav")


def validate(j):
    d = j.duel
    if (j.level not in (1,3) or type(d.get("seed"))!=int
            or any(not 0<=d[k]<=1 for k in ("palm","aim","progress","grip"))
            or not -1<=d["miss"]<=j.elapsed or d.get("broken") is not False
            or not READY<=end(j)<=READY+span(j)+1e-6
            or (not j.grade and abs(end(j)-READY-span(j))>.0001)
            or (j.grade and (j.elapsed+.0001<end(j) or d["progress"]!=1))):
        raise ValueError("徒手捞鱼记录错误")
