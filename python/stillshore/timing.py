"""Seconds of performance time. A saved job keeps its own duration."""

# The axe recording is a single stroke with the accent 120 ms in.
AXE_CYCLE = 27136 / 44100
CHOP_SECONDS = 6.8
STROKES = tuple(.83 + i*AXE_CYCLE for i in range(5))
BREAK = STROKES[-1] + .045
LAND = BREAK + 1.02
LIFT = 5.72
PICKUP_CONTACT = .44  # fraction of the gesture, after the walk
LOG_SECONDS = 1.65
BOX_HITS = (.30,.52,.74)
LAMP_TAPS = (.24,.38)
LOGS_READY = LIFT-PICKUP_CONTACT*LOG_SECONDS

# Keep the old save's six units of construction work, three stages per project.
STAGE_WORK = 2.
STAGE_SECONDS = 2.35
DURATIONS = {
    "watch":3.8, "search":2.3, "eat":2.8, "drink":1.65, "fill":2., "bandage":2.4,
    "chop":CHOP_SECONDS, "fish":5., "hunt":3., "open":2.9, "light":2.1,
    "feed":2., "rest":3.6, "build":STAGE_SECONDS, "dig":3.6, "board":1.1,
    "land":1.1, "destroy":3.6, "beacon":3.5,
}


# Separate sweeps in a single uninterrupted action. Saved short jobs use
# the original single gesture, even if loaded alongside the new animations.
SEA_SWEEP = 2.7
SEA_LABELS = {
    "surface": ("顺流看水面", "捞取漂浮物"),
    "cabin": ("探入船舱", "搜查舱底"),
    "wreck": ("试探船板", "摸索夹缝", "拉出遗物"),
}


def sea_steps(g,job):
    if not job or job.name not in ("search","inspect") or not (g.boating or g.swimming==1):
        return ()
    if g.tile(*job.target).obj in (36,37):
        return SEA_LABELS["cabin" if job.name=="inspect" else "wreck"]
    return SEA_LABELS["surface"] if g.boating else ()


def sweep(job,steps):
    n = len(steps) if steps and job.duration>=2*SEA_SWEEP else 1
    pos = min(n,n*job.elapsed/job.duration)
    i = min(n-1,int(pos))
    return i,pos-i,n


def chop_time(job):
    return job.elapsed / job.duration * CHOP_SECONDS


def catch_impact(job):
    return min(job.duration, .42 if job.product != -1 else .46)*.48


def catch_progress(job):
    # The net still lands before the animal bolts. Only the follow-through
    # lasts longer. Old in-flight saves keep the original contact time.
    impact = catch_impact(job)
    if job.elapsed <= impact:
        return .48 * job.elapsed/impact
    return min(1., .48 + .52*(job.elapsed-impact)/(job.duration-impact))


def tree_progress(job):
    if job.beats:
        from . import shake
        end = shake.release(job)
        if job.elapsed<.64:
            return .218*job.elapsed/.64
        if job.elapsed<=end:
            return .218+.099*(job.elapsed-.64)/(end-.64)
        return .317+.683*(job.elapsed-end)/(job.duration-end)
    # The first pull gives the player time to read the cue.
    u = job.elapsed/job.duration
    return u*.317/.43 if u<.43 else .317+(u-.43)*.683/.57
