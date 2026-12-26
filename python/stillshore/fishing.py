"""New casts use the pursuit gauge. Existing saved fights finish under their original rules."""
from functools import lru_cache
from random import Random
from . import handfish, fishtrack

LEVELS = ("轻松","普通","困难","险峻")
STYLES = ("折返","潜游","快尾","巡游")
GOLD = .86
WARN = (.51,.47,.41,.38)


def safe(j):
    return (.48,.52,.57,.61)[j.level]


def power(j):
    # Burst/slow swimmer, clipped dart, or an accelerating run.
    return (1.02,.93,1.19,1.)[j.duel["seed"]%4]


def setup(g,j):
    fishtrack.setup(g,j)


def phases(j):
    if fishtrack.active(j):
        return fishtrack.phases(j)
    if handfish.active(j):
        return handfish.phases(j)
    # Preserve in-flight casts from version 22.
    if j.name=="scoop":
        return .55,4.75+j.level*.42,1.05
    return 1.28,5.9+j.level*.58,1.78


@lru_cache(maxsize=128)
def schedule(seed,level,span):
    r = Random(seed)
    count = (2,2,3,4)[level]
    step = span/count
    style = seed%4
    # Even the quickest feint has an advance cue and a clear recovery.
    events = []
    for i in range(count):
        shift = (.105*(-1)**i,.06,-.085,(.45-i/(count-1))*.18)[style]
        at = step*(i+.495+shift+r.uniform(-.057,.057))
        duration = (.58,.67,.58,.5)[level]*(1.,1.19,.81,.97)[style]*r.uniform(.91,1.09)
        events.append((at,at+duration))
    return tuple(events)


def events(j):
    return schedule(j.duel['seed'],j.level,phases(j)[1])


def state(j,now=None):
    if fishtrack.active(j):
        return fishtrack.state(j,now)
    if handfish.active(j):
        return handfish.mode(j)
    start,span,_ = phases(j)
    t = (j.elapsed if now is None else now)-start
    if t<0:
        return 'cast'
    if (j.elapsed if now is None else now)>=start+span or j.duel['broken']:
        return 'done'
    for a,b in events(j):
        if a<=t<b:
            return 'run'
        if a-WARN[j.level]<=t<a:
            return 'warn'
    return 'pull'


def tick(g,j,dt):
    if fishtrack.active(j):
        return fishtrack.tick(g,j,dt)
    if handfish.active(j):
        return handfish.tick(g,j,dt)
    d = j.duel
    start,span,end = phases(j)
    limit = start+span
    first = max(start,j.elapsed-dt)
    last = min(j.elapsed,limit)
    if first>=last or d["broken"]:
        return
    # Subdivide on long frames so a short run is never skipped.
    # The warning is a safe release window, never part of the required pull.
    warning = WARN[j.level]
    goal = (span-sum(b-a+warning for a,b in events(j)))*(.94,.985,1.015,1.045)[j.level]
    hand = j.name=="scoop"
    strength = power(j)
    before = d["progress"]
    u = first
    while u<last:
        step = min(1/90,last-u)
        moment = u+step*.5
        mode = state(j,moment)
        d["grip"] = d.get("grip",0.)+(float(g.pulling)-d.get("grip",0.))*min(1.,step*13)
        if mode=="run":
            a,b = next((a,b) for a,b in events(j) if a<=moment-start<b)
            burst = (moment-start-a)/(b-a)
            push = (.69+.62*burst if j.duel['seed']%4==3 else 1.19-.38*burst)*strength
            if g.pulling:
                d["strain"] += step*push*(1.20,1.37,1.60,1.86)[j.level]
                d["progress"] -= step*push*(.18 if hand else .125)
            else:
                d["strain"] -= step*1.44
                d["progress"] -= step*.043*push
        elif g.pulling:
            d["strain"] += step*(.13,.17,.2,.23)[j.level]*(1.7 if mode=='warn' else 1)
            d["progress"] += step*(.58 if mode=='warn' else 1.)/goal
        else:
            d["strain"] -= step*1.22
            if mode=="pull":
                d["progress"] -= step*(.047+.014*j.level)
        if (not g.pulling and d['strain']<.12 and d['progress']>.03
                and any(u<start+b<=u+step for a,b in events(j))):
            d["progress"] += .055 if hand else .042
            d["last_evade"] = u+step
        d["strain"] = max(0.,min(1.,d["strain"]))
        d["progress"] = max(0.,min(1.,d["progress"]))
        u += step
        if d["strain"]>=1:
            d["broken"] = True
            j.elapsed = limit
            j.grade = 0
            g.audio_events.append('splash.ogg' if hand else 'field_twig.wav')
            return
    if not d.get("landed") and before<safe(j)<=d["progress"]:
        d["landed"] = True
        g.audio_events.append("field_scoop.wav" if hand else "field_hand.wav")
    if last>=limit:
        j.grade = 2 if d["progress"]>=GOLD else int(d["progress"]>=safe(j))


def validate(j):
    if fishtrack.active(j):
        return fishtrack.validate(j)
    d = j.duel
    if not d:
        if d!={}:
            raise ValueError("鱼线记录错误")
        return
    if isinstance(d,dict) and handfish.active(j):
        return handfish.validate(j)
    if isinstance(d,dict):
        d.setdefault("grip",0.)
    if (not isinstance(d,dict) or j.name not in ('fish','scoop')
            or type(d.get('seed'))!=int or type(d.get('broken'))!=bool
            or not 0<=d['progress']<=1 or not 0<=d['strain']<=1
            or not 0<=d.get("grip",0)<=1 or not 0<=d.get("last_evade",0)<=j.duration
            or type(d.get("landed",False))!=bool or abs(j.duration-sum(phases(j)))>.001):
        raise ValueError("鱼线记录错误")


def pose_time(j):
    start,span,end = phases(j)
    a,b = (.28,.55) if j.name=='fish' else (.32,.70)
    if j.elapsed<start:
        return a*j.elapsed/start
    if j.elapsed<start+span:
        return a+(b-a)*(j.elapsed-start)/span
    return min(1.,b+(1-b)*(j.elapsed-start-span)/end)
