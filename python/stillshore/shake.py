"""Three alternating bends of the same branch drive the hands, crown and input."""
import math


def setup(g,j):
    from . import ecology, botany
    available = len(ecology.stock(g,j.target))
    if available<2:
        # No bonus possible on the last twig. Don't ask for three taps.
        j.duration = 2.85
        j.beats = []
        return
    j.level = 2 if g.tile(*j.target).obj==34 else int(botany.stage(g,j.target) in (2,3))
    j.beats = [0,0,0]
    j.duration = release(j)+2.03


def period(j):
    return (.92,.82,.74,.69)[j.level]+(.03,-.04,.02,-.01)[j.variant]


def peak(j,i):
    return .51+period(j)*(.65+i)


def release(j):
    return peak(j,2)+.30


def bend(j,lag=0.):
    """The wrist leads the bough. Let it spring back after the last hit."""
    t = j.elapsed-lag
    first = peak(j,0)
    half = period(j)/2
    if t<first-half:
        return 0.
    if t<first:
        u = (t-first+half)/half
        # Ease in, meeting the cosine exactly before the cue opens.
        return math.sin(u*math.pi/2)*min(1.,u/.40)
    last = peak(j,2)
    if t>last+window(j):
        u = (t-last-window(j))/.35
        if u>=1.:
            return 0.
        angle = window(j)*math.pi/period(j)
        # Continue at the same velocity as the branch had when let go.
        v = .35*math.sin(angle)*math.pi/period(j)
        return (1-u)**2*((1+2*u)*math.cos(angle)-v*u)
    return math.cos((t-first)*math.pi/period(j))


def window(j):
    return period(j)*(.28,.26,.24,.23)[j.level]


def nearest(j):
    return min(range(3),key=lambda i:abs(j.elapsed-peak(j,i)))


def tap(g,j):
    if not j.beats or j.elapsed<.38 or j.elapsed>=release(j):
        return
    i = nearest(j)
    if j.beats[i]:
        return
    delta = abs(j.elapsed-peak(j,i))
    if i==0 and j.elapsed<peak(j,0)-.38:
        return
    if delta<=window(j):
        j.beats[i] = 2 if delta<=window(j)*.49 else 1
        j.grade = min(2,sum(b>0 for b in j.beats))
        g.audio_events.append("field_pluck.wav" if j.beats[i]==2 else "field_gather_forest_0.wav")
    else:
        j.beats[i] = -1
        j.stop = j.elapsed-peak(j,i)
    j.attempted = True


def quantity(j):
    return 1+j.grade+int(bool(j.beats) and sum(j.beats)>=5)


def validate(j):
    if j.beats is not None and (j.name!='search' or not isinstance(j.beats,list)
            or len(j.beats) not in (0,3)
            or j.beats and abs(j.duration-release(j)-2.03)>.001
            or any(type(x)!=int or x not in (-1,0,1,2) for x in j.beats)
            or j.grade!=min(2,sum(b>0 for b in j.beats))):
        raise ValueError("摇树记录有误")
