"""Exercise a fresh journey through normal commands, including resource gathering."""
from collections import deque
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from stillshore.model import Game, C, MATERIALS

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
        if not(game.route or game.job or game.queued) and game.state=='play':
            return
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
            t=game.tile(*n)
            valid=(t.art==1 and t.obj not in (36,37)) if game.boating else (t.art not in (1,3) and t.obj not in (25,26,27,28,34) and t.cache<0)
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

# Reach a clearing and gather every recipe ingredient through repeated searches.
clearing=nearest(lambda t:t.art in (0,4) and t.obj==-1 and t.kind==0)
walk(clearing)
for _ in range(120):
    if all(game.inventory.get(i,0)>=n for i,n in {143:20,145:20,147:12,149:8}.items()):break
    action('search')
action('craft',product=C['ROHAXT'])
action('craft',product=C['ROHHAMMER'])
action('craft',product=C['ROHSTREICHHOLZ'])
action('craft',product=180)
# Harvest actual trees for the canoe and fire.
for _ in range(3):
    tree=nearest(lambda t:25<=t.obj<=28,True)
    walk(tree,True);action('chop',tree)
# Build a canoe and salvage the telescope from the starting wreck.
coast=nearest(lambda t:t.art==2 and t.obj==-1 and t.kind==0)
while not any(game.tile(*p).art==1 and game.tile(*p).obj==0 for p in game.neighbors(*coast)):
    coast=next((x,y) for x in range(60) for y in range(60) if game.tile(x,y).art==2 and game.tile(x,y).obj==-1 and any(game.tile(*p).art==1 and game.tile(*p).obj==0 for p in game.neighbors(x,y)) and path_to((x,y)) is not None)
walk(coast);action('build',coast,40);action('board',coast)
wreck=next((x,y) for x in range(60) for y in range(60) if game.tile(x,y).obj==36)
walk(wreck,True);action('search',wreck)
assert game.own(C['ROHFERNROHR'])
walk(coast,True);action('land',coast)
# Establish SOS and a live campfire, then sustain the signal until rescue.
for product in (42,46):
    ground=nearest(lambda t:t.art!=1 and t.obj==-1 and t.kind==0)
    walk(ground);action('build',ground,product)
    if product==46: action('light',ground)
# Regularly eat, drink and maintain health through explicit commands while waiting.
for _ in range(10000):
    if game.state.startswith('rescue') or game.state=='credits':break
    if game.state=='night':game.morning()
    if game.state=='play' and game.water<40:
        stream=nearest(game.freshwater,True);walk(stream,True);action('drink',stream)
    if game.state=='play' and game.food<40:
        bush=nearest(lambda t:t.obj==29 and t.crop<=0);walk(bush);action('eat',bush)
    game.update(.1)
assert game.state.startswith('rescue')
for _ in range(15000):
    game.update(.1)
    if game.state=='credits':break
assert game.state=='credits'
result={'seed':42,'completed':True,'day':game.day,'actions':len(log),'telescope_salvaged':True,'materials_gathered_by_search':True,'trees_harvested':3,'health':game.health}
print(json.dumps(result,ensure_ascii=False))
