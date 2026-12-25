"""Exercise a fresh journey through normal commands, including resource gathering."""
from collections import deque
import math
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from stillshore.model import Game, C, MATERIALS
from stillshore import shake, beacon, ecology, rhythm, seasons, rescue

game=Game(42)
game.finish_intro()
log=[]

def tick_until_idle(limit=10000):
    for _ in range(limit):
        if game.state=='critical':
            raise AssertionError('Unexpected critical health')
        if game.state=='night':
            game.morning()
        if game.state=='sleep_exit':
            game.update(.1)
            continue
        if not(game.route or game.job or game.queued) and game.state=='play' and game.minute<seasons.BEDTIME:
            return
        if game.job and game.job.beats:
            if abs(game.job.elapsed-shake.peak(game.job,shake.nearest(game.job)))<.06:
                rhythm.tap(game)
        elif rhythm.active(game) and not game.job.attempted:
            u,aim=rhythm.cursor(game)
            if abs(u-aim)<.045:rhythm.tap(game)
        game.update(.1)
    raise AssertionError('Command did not settle')

def path_to(target, adjacent=False):
    goals=set(game.neighbors(*target)) if adjacent else {target}
    start=game.position
    queue=deque([start]);parent={start:None}
    while queue:
        p=queue.popleft()
        if p in goals:
            route=[]
            while p!=start:
                route.append(p);p=parent[p]
            return list(reversed(route))
        for n in game.neighbors(*p):
            valid=game.walkable(*n,explored=False)
            if valid and n not in parent:
                parent[n]=p;queue.append(n)
    return None

def walk(target, adjacent=False):
    route=path_to(target,adjacent)
    assert route is not None, ('unreachable',target)
    for p in route:
        assert game.tile(*p).seen
        game.move_to(p);tick_until_idle()

def action(name,target=None,product=-1):
    assert game.request(name,target,product), (name,game.notice,game.position,target,product)
    tick_until_idle()
    log.append(name)

def nearest(predicate, adjacent=False):
    choices=sorted(((abs(x-game.x)+abs(y-game.y),(x,y)) for x in range(60) for y in range(60) if predicate(game.tile(x,y))),key=lambda p:p[0])
    for _,p in choices:
        if path_to(p,adjacent) is not None:
            return p
    raise AssertionError('No reachable target')

# Walk between actual patches and use timing input on trees. Never grant supplies.
need={143:15,145:15,147:5,149:6}
for _ in range(110):
    wanted={i for i,n in need.items() if game.inventory.get(i,0)<n}
    if not wanted:break
    targets=[]
    for x,col in enumerate(game.tiles):
        for y,t in enumerate(col):
            p=x,y
            if t.art not in (0,2,4) or t.cache>=0 or ecology.wait(game,p):continue
            items=ecology.stock(game,p)[:3 if t.obj in ecology.TREES else 1]
            if wanted.intersection(items):
                targets.append((abs(x-game.x)+abs(y-game.y),p))
    p=next(p for _,p in sorted(targets) if path_to(p) is not None)
    walk(p)
    action('search',p)
assert all(game.inventory.get(i,0)>=n for i,n in need.items())
action('craft',product=C['ROHAXT'])
action('craft',product=C['ROHHAMMER'])
action('craft',product=C['ROHSTREICHHOLZ'])
action('craft',product=180)
if "--beacon" in sys.argv:
    for _ in beacon.PARTS:
        box=nearest(lambda t:t.cache>=0,True)
        walk(box,True)
        action('open',box)
    assert len(game.lamp_parts)==len(beacon.PARTS)
    # Carry the four pieces until the two bearings meet.
# Harvest actual trees for the canoe and fire.
for _ in range(6):
    tree=nearest(lambda t:25<=t.obj<=28,True)
    walk(tree,True);action('chop',tree)
# Build a canoe and salvage the telescope from the starting wreck.
coast=nearest(lambda t:t.art==2 and t.obj==-1 and t.kind==0)
while not any(game.tile(*p).art==1 and game.tile(*p).obj==0 for p in game.neighbors(*coast)):
    coast=next((x,y) for x in range(60) for y in range(60) if game.tile(x,y).art==2 and game.tile(x,y).obj==-1 and any(game.tile(*p).art==1 and game.tile(*p).obj==0 for p in game.neighbors(x,y)) and path_to((x,y)) is not None)
walk(coast)
if game.find_at(coast):action('gather',coast)
action('build',coast,40);action('board',coast)
wreck=next((x,y) for x in range(60) for y in range(60) if game.tile(x,y).obj==36)
walk(wreck,True);action('search',wreck)
assert game.own(C['ROHFERNROHR'])
if not rescue.has_chart(game):
    other=next((x,y) for x in range(60) for y in range(60) if game.tile(x,y).obj==37)
    walk(other,True)
    action('salvage',other)
walk(coast,True);action('land',coast)
# Read the sailing route on the ridge, then lay out a pair of leading lights.
for _ in range(rescue.VIEWS):
    choices = [p for outer,h in rescue.ridges(game) for p in outer
               if rescue.metres(game,p)>=h and all(rescue.bearing(game,p)[0]!=rescue.bearing(game,q)[0] for q in game.observations)]
    peak=min(choices,key=lambda p:(math.dist(game.position,p),p))
    walk(peak)
    action('watch')
assert game.surveyed and game.bay
if "--beacon" in sys.argv:
    beach=next(p for p in sorted(rescue.ground(game),key=lambda p:math.dist(game.bay,p))
               if game.tile(*p).art==2 and game.tile(*p).obj==-1 and p not in game.finds
               and rescue.in_bay(game,p) and any(game.tile(*q).art==1 for q in game.neighbors(*p)))
    walk(beach)
    action("beacon",beach)
    assert game.lamp_site==beach
sos=nearest(lambda t:t.art in (0,2,4) and t.obj==-1 and t.kind==0 and t.cache<0
            and (not game.lamp_site or t is not game.tile(*game.lamp_site)))
walk(sos)
if game.find_at(sos):action('gather',sos)
action('build',sos,42)
points = [game.lamp_site] if game.lamp_site else []
while len(points)<2:
    candidates = [(x,y) for x,c in enumerate(game.tiles) for y,t in enumerate(c)
                  if t.art==2 and t.obj==-1 and t.kind==0 and t.cache<0 and (x,y) not in game.finds
                  and (x,y)!=game.bay and (x,y)!=game.lamp_site
                  and (rescue.front(game,(x,y)) if not points else rescue.relay(game,[*points,(x,y)]))]
    p = next(p for p in sorted(candidates,key=lambda p:abs(game.x-p[0])+abs(game.y-p[1]))
             if path_to(p) is not None)
    walk(p)
    action('build',p,46)
    action('light',p)
    points.append(p)
assert rescue.relay(game,rescue.lights(game)[1])
walk(game.bay)
smoked=False
exchanges=0
# Regularly eat, drink and maintain health through explicit commands while waiting.
for _ in range(10000):
    if game.state.startswith('rescue') or game.state=='credits':break
    if game.state=='night':game.morning()
    if game.state=='play' and game.signal>=85*3600 and not rescue.smoke_ready(game):
        walk(points[0],True)
        assert game.request("feed",points[0],mix={147:1}), (game.notice,game.inventory)
        tick_until_idle()
        assert game.smoke
        smoked=True
        log.append("feed")
    if game.state=='play' and game.signal>=rescue.HAIL:
        walk(game.bay)
        assert not rescue.missing(game), (game.position,game.notice,rescue.missing(game))
        assert rescue.reply(game,rescue.code(game))
        exchanges+=1
    if game.state=='play' and game.water<40:
        stream=nearest(game.freshwater,True);walk(stream,True);action('drink',stream)
    if game.state=='play' and game.food<40:
        bush=nearest(lambda t:t.obj==29 and t.crop<=0);walk(bush);action('eat',bush)
    game.update(.1)
assert game.state.startswith('rescue')
for _ in range(15000):
    game.update(.1)
    if game.state=='credits':break
assert game.state=='credits' and exchanges==2
result={'seed':42,'completed':True,'day':game.day,'actions':len(log),'telescope_salvaged':True,'materials_gathered_by_search':True,'trees_harvested':6,'surveyed':game.surveyed,'lights':len(points),'signal':game.signal/3600,'health':game.health}
result["beacon_lit"] = game.lamp_site is not None
result.update(replies=exchanges,smoked=smoked,bay=game.bay,observations=log.count("watch"))
print(json.dumps(result,ensure_ascii=False))
