"""Choose one-shot action sounds from the actual target and recipe."""
from . import forage as f, habitats as h
from .model import TRUNKS


def surface(g, p):
    t = g.tile(*p)
    if g.freshwater(t) or t.art == 1:
        return "water"
    if t.obj in TRUNKS:
        return "forest"
    if t.art == 2:
        return "sand"
    if t.art==4 or any(g.freshwater(g.tile(*q)) for q in g.neighbors(*p)):
        return "water"
    zone = h.zone(g.seed,*p,t)
    if zone == h.BEACH:
        return "sand"
    if zone in (h.FOREST,h.GROVE):
        return "forest"
    return "rock" if zone==h.ROCK else "grass"


def sound(g, job, take):
    if job.name in ("search","gather"):
        return f"field_{job.name}_{surface(g,job.target)}_{take%2}.wav"
    if job.name == "craft":
        return f"field_craft_{job.product}.wav"
    if job.name == "catch":
        kind = {f.CRAB_NET:"scoop", f.BUG_NET:"sweep"}.get(job.product,"hand")
        return "field_"+kind+".wav"


def pickup(item):
    if item in (145,f.SHELL,f.BOTTLE,f.FLINT,f.BELL):
        return "field_pebble.wav"
    if item in (143,f.DRIFT,f.MARK,f.TAG,f.WOODPILE):
        return "field_twig.wav"
    return "field_pluck.wav"


def cues(g,job,take):
    """One-shot sample starts, paired to the same gestures as the cels."""
    from . import timing
    from .model import TREES
    d = job.duration
    name = job.name
    steps = timing.sea_steps(g,job)
    if steps and d>=2*timing.SEA_SWEEP:
        n = len(steps)
        result = []
        for i in range(n):
            start = i*d/n
            if i==n-1 and g.tile(*job.target).obj in (36,37):
                result.append((start+.19,"salvage.ogg",.36,6))
            else:
                result.append((start+.57,f"field_search_water_{(i+take)%2}.wav",.31,6))
            result.append((start+1.63,f"field_gather_water_{i%2}.wav",.27,7))
        return result
    if name in ("inspect","search") and g.tile(*job.target).obj in (36,37):
        return [(.08*d,"salvage.ogg",.42,6),(.61*d,"field_gather_water_1.wav",.33,7)]
    if name=="craft" and job.product in f.COOKING:
        return [(.1*d,sound(g,job,take),.36,6),(.27*d,"simmer.ogg",.32,7)]
    if name in ("pick","harvest","sow"):
        return [(.26*d,"field_gather_grass_0.wav",.39,6),(.58*d,"field_pluck.wav",.36,7)]
    if name in ("water","seawater","snuff"):
        return [(.14*d,"fill.wav",.43,6),(.44*d,"splash.ogg",.24,7)]
    if name=="watch":
        return [(.1*d,"field_hand.wav",.4,6),(.8*d,"field_twig.wav",.2,7)]
    if name=="warm":
        return [(.2*d,"knistern.wav",.32,6)]
    if name=="chop":
        rate = d/timing.CHOP_SECONDS
        gains = (.53,.50,.57,.56,.65)
        return [(hit*rate-.12,f"tree_axe{(i+take)%3}.wav",gains[i],6)
                for i,hit in enumerate(timing.STROKES)]+[
            (timing.LAND*rate-1.026,"tree_fall.wav",.52,7)]
    if name=="eat":
        return [(.25*d,"field_gather_grass_0.wav",.27,6),
                (.37*d,"field_pluck.wav",.43,7),(.635*d,"eat.wav",.5,6)]
    if name=="search" and g.tile(*job.target).obj in TREES:
        if job.beats:
            from . import shake
            return [(shake.peak(job,i)-.35,f"tree_rustle{(take+i)%2}.wav",gain,6+i%2)
                    for i,gain in enumerate((.52,.60,.55))]+[
                        (d-1.11,"tree_brush.wav",.38,7)]
        return [(.39*d-.35,f"tree_rustle{take%2}.wav",.52,6),
                (.66*d,"tree_brush.wav",.32,7)]
    if name=="gather" and job.product==f.WOODPILE:
        return [(.05,"tree_brush.wav",.34,6),(timing.PICKUP_CONTACT*d,"field_twig.wav",.14,7)]
    if name=="gather":
        return [(.09*d,sound(g,job,take),.48,6),(timing.PICKUP_CONTACT*d,pickup(job.product),.4,7)]
    if job.duel:
        from . import fishing, handfish, fishtrack
        if fishtrack.active(job):
            return [(.18,"angel.wav" if name=="fish" else "field_gather_water_0.wav",.32,6),
                    (fishtrack.limits(job)[0],"field_gather_water_1.wav",.24,7)]
        if handfish.active(job):
            return [(.23,"field_gather_water_0.wav",.29,6)]
        start,span,_ = fishing.phases(job)
        return [(.16,"angel.wav" if name=="fish" else "field_gather_water_0.wav",.35,6),
                *((start+a-fishing.WARN[job.level],"field_gather_water_0.wav",.22,6) for a,_ in fishing.events(job)),
                *((start+a,"splash.ogg",.28,7) for a,_ in fishing.events(job)),
                (start+span+.18,"field_gather_water_1.wav",.34,6)]
    if name=="scoop":
        return [(.35*d,"field_gather_water_0.wav",.3,6),(.69*d,"platsch.wav",.24,7)]
    if name=="fish":
        return [(.125*d,"angel.wav",.44,6),(.56*d,"splash.ogg",.38,6),
                (.82*d,"field_twig.wav",.23,6)]
    if name=="use":
        clip = {f.CURED:'eat.wav',f.RATION:"eat.wav",f.ROAST:"eat.wav",f.GRILLED:'eat.wav',f.FRUIT:"eat.wav",f.COCONUT:"trinken.wav",f.BALM:"bandage.wav"}.get(job.product,"knistern.wav")
        return [((.45 if clip=="eat.wav" else .23)*d,clip,.5,6)]
    if name in ("light","feed"):
        return [(.35*d,"field_twig.wav",.32,6),(.49*d,"knistern.wav",.51,7)]
    if name=="open":
        return [(t*d,"hammer.wav",gain,6) for t,gain in zip(timing.BOX_HITS,(.43,.49,.64))]+[
            (timing.BOX_HITS[-1]*d,"field_twig.wav",.48,7),(.86*d,"field_hand.wav",.4,7)]
    if name=="beacon":
        return [(t*d,"hammer.wav",.41,6) for t in timing.LAMP_TAPS]+[
            (.52*d,"field_hand.wav",.45,7),(.69*d,"field_pebble.wav",.28,6),
            (.81*d,"knistern.wav",.37,7)]
    if name in ("build","dig","destroy","uproot","plant","repair"):
        shovel = name in ("dig","uproot","plant") or (name=="build" and job.product==38)
        clip = "schaufeln.wav" if shovel else "hammer.wav"
        cycle = .86 if shovel else timing.AXE_CYCLE if name=="destroy" else .62
        lead = .14 if shovel else .12 if name=="destroy" else .24
        return [(lead+i*cycle,clip,.46,6) for i in range(7) if .1*d<=lead+i*cycle<.94*d]
    if name in ("drink","fill","bandage","hunt"):
        start,clip = {"drink":(.26,"trinken.wav"),"fill":(.17,"fill.wav"),
                      "bandage":(.24,"bandage.wav"),"hunt":(.54,"schleuder.wav")}[name]
        return [(start*d,clip,.5,6)]
    clip = sound(g,job,take)
    if name=="craft" and d>=5:
        return [(.16*d,clip,.47,6),(.56*d,clip,.36,7)]
    if clip:
        return [({"search":.19,"craft":.10}.get(name,0)*d,clip,.58,6)]
    return []
