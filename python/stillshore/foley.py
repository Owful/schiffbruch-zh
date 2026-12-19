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
    if name=="chop":
        rate = d/timing.CHOP_SECONDS
        return [((hit-.12)*rate,"faellen.wav",.75,6) for hit in timing.STROKES]+[
            (timing.BREAK*rate,"baumfaellt.wav",.65,7)]
    if name=="eat":
        return [(.25*d,"field_gather_grass_0.wav",.27,6),
                (.37*d,"field_pluck.wav",.43,7),(.635*d,"eat.wav",.5,6)]
    if name=="search" and g.tile(*job.target).obj in TREES:
        twig = (.244,.32) if job.variant>=2 else (.29,)
        return [(.22*d,sound(g,job,take),.54,6),
                *((hit*d,"field_twig.wav",.33,7) for hit in twig),(.68*d,"field_pluck.wav",.26,7)]
    if name=="gather":
        return [(.09*d,sound(g,job,take),.48,6),(timing.PICKUP_CONTACT*d,pickup(job.product),.4,7)]
    if name=="fish":
        return [(.125*d,"angel.wav",.44,6),(.56*d,"field_gather_water_1.wav",.48,6),
                (.82*d,"field_twig.wav",.23,6)]
    if name=="use":
        clip = {f.RATION:"eat.wav",f.ROAST:"eat.wav",f.BALM:"bandage.wav"}.get(job.product,"knistern.wav")
        return [((.45 if clip=="eat.wav" else .23)*d,clip,.5,6)]
    if name in ("light","feed"):
        return [(.35*d,"field_twig.wav",.32,6),(.49*d,"knistern.wav",.51,7)]
    if name in ("open","build","dig","destroy"):
        shovel = name=="dig" or (name=="build" and job.product==38)
        clip = "schaufeln.wav" if shovel else "hammer.wav"
        cycle = .8 if name=="open" else .86 if shovel else timing.AXE_CYCLE if name=="destroy" else .62
        lead = .14 if shovel else .12 if name=="destroy" else .24
        return [(lead+i*cycle,clip,.46,6) for i in range(7) if .1*d<=lead+i*cycle<.94*d]
    if name in ("drink","fill","bandage","hunt"):
        start,clip = {"drink":(.26,"trinken.wav"),"fill":(.17,"fill.wav"),
                      "bandage":(.24,"bandage.wav"),"hunt":(.54,"schleuder.wav")}[name]
        return [(start*d,clip,.5,6)]
    clip = sound(g,job,take)
    if clip:
        return [({"search":.19,"craft":.10}.get(name,0)*d,clip,.58,6)]
    return []
