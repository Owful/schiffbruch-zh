"""One-button fishing. The fish and the painted gold window share a trajectory."""
import math

STYLES = ("折返", "潜游", "快尾", "巡游")
# Half-width of the gold band, crossing period and attainable pointer speed.
WINDOW = (.156, .143, .132, .121)
PERIOD = (5.75, 5.3, 4.95, 4.65)
SPEED = (.67, .705, .755, .80)
COAST = .105
GRACE = .16
# Lost fraction per second when clearly outside the band, before the sustained-miss ramp.
DRAIN = (.26, .26, .28, .29)


def active(job):
    return job is not None and isinstance(job.duel, dict) and "cursor" in job.duel


def limits(j):
    if j.name == "scoop":
        return .95, 12.5 if j.level == 3 else 11.5, 1.2
    return 1.28, 10. + .5*j.level, 1.78


def setup(g,j):
    x,y = j.target
    # Retry the same hand catch on the same path. A new cast hooks a new fish.
    seed = g.seed*17+x*19+y*7 if j.name=="scoop" else g.seed*131+g.day*257+x*61+y+g.search_count*10007
    j.duel = dict(seed=seed,cursor=.5,velocity=0.,progress=.18,grip=0.,strain=0.,
                  contact=0.,centre=0.,away=0.,resolved=False)
    j.duration = sum(limits(j))


def phases(j):
    start,_,tail = limits(j)
    return start, j.duration-tail-start, tail


def target(j,at=None):
    start,span,_ = phases(j)
    t = min(span,max(0.,(j.elapsed if at is None else at)-start))
    seed = j.duel["seed"]
    phase = (seed//8%19)*math.tau/19
    u = t*math.tau/PERIOD[j.level]
    # Smooth, bounded turns. Each path starts near the centre, before the first run.
    style = seed%4
    u += (.18*math.sin(2*u+phase), .29*math.sin(u+phase),
          .12*math.sin(3*u+phase), .22*math.sin(.65*u+phase))[style]
    return .5+(.332 if seed%8<4 else -.332)*math.sin(u)


def gap(j,at=None):
    return (target(j,at)-j.duel["cursor"])/WINDOW[j.level]


def state(j,at=None):
    if j.duel["resolved"]:
        return "done"
    if (j.elapsed if at is None else at)<limits(j)[0]:
        return "cast"
    dist = abs(gap(j,at))
    return "gold" if dist<=.5 else "steady" if dist<=1. else "follow"


def finish(g,j,t,success):
    d = j.duel
    d["resolved"] = True
    j.duration = t+limits(j)[2]
    if success:
        d["progress"] = 1.
        accuracy = d["contact"] / (t-limits(j)[0])
        j.grade = 1 + int(accuracy>=.78 and d["centre"]>=.47*d["contact"])
        g.audio_events.append("field_scoop.wav" if j.name=="scoop" else "field_hand.wav")
    else:
        j.grade = 0
        g.audio_events.append("splash.ogg")


def tick(g,j,dt):
    d = j.duel
    if d["resolved"]:
        return
    start,span,_ = limits(j)
    t = max(start,j.elapsed-dt)
    stop = min(j.elapsed,start+span)
    speed = SPEED[j.level] * (1 if g.pulling else -1)
    needed = (6.05 if j.name=="scoop" else 4.35)+.31*j.level
    while stop-t>1.e-10:
        h = min(1/120,stop-t)
        # Integrate drag analytically. Keep fast taps useful even on a slow frame.
        dv = (speed-d["velocity"])*(-math.expm1(-h/COAST))
        dx = speed*h-COAST*dv
        d["velocity"] += dv
        d["cursor"] = min(1.,max(0.,d["cursor"]+dx))
        if d["cursor"] in (0.,1.):
            d["velocity"] = 0.
        t += h
        dist = abs(gap(j,t))
        if dist<=1.:
            d["away"] = 0.
            d["contact"] += h
            if dist<=.5:
                d["centre"] += h
            d["progress"] += h*(1.10 if dist<=.5 else .88)/needed
        else:
            d["away"] += h
            # Charge only the part of a frame past the turn buffer.
            elapsed = d["away"]-GRACE
            if elapsed>0.:
                loss = DRAIN[j.level]*min(1.,.45+.69*(dist-1.))
                # A long miss ramps up over .70 s, while a near miss costs less.
                loss *= 1.+.30*min(1.,max(0.,elapsed-.25)/.70)
                d["progress"] = max(0.,d["progress"]-min(h,elapsed)*loss)
        d["strain"] += (min(1.,dist/3.)-d["strain"])*h*6
        d["grip"] += (float(g.pulling)-d["grip"])*h*11
        if d["progress"]>=1.:
            finish(g,j,t,True)
            return
        if d["progress"]<=0:
            finish(g,j,t,False)
            return
    if j.elapsed>=start+span-1.e-9:
        finish(g,j,start+span,False)


def validate(j):
    d = j.duel
    start,span,tail = limits(j)
    end = j.duration-tail
    if (j.name not in ("fish","scoop") or type(d.get("seed"))!=int
            or type(d.get("resolved"))!=bool
            or any(not 0<=d[k]<=1 for k in ("cursor","grip","strain","progress"))
            or not -1<=d["velocity"]<=1
            or not 0<=d["centre"]<=d["contact"]<=span+1.e-6
            or not 0<=d["away"]<=span+1.e-6
            or not start<=end<=start+span+1.e-6
            or bool(j.grade)!=(d["progress"]==1)
            or (d["resolved"] and j.elapsed+1.e-6<end)
            or (not d["resolved"] and (j.grade or abs(end-start-span)>1.e-6 or j.elapsed>=end))):
        raise ValueError("跟鱼进度无效")
