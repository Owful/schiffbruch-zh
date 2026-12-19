"""Seeded island mesh and connected rivers using the original thirteen tiles."""
from collections import deque
import heapq
import math
from . import habitats
from .model import LAKE

SIZE = 60
DIRECTIONS = ((-1, 0), (0, -1), (1, 0), (0, 1))


class UnsuitableIsland(ValueError):
    pass


def generate(game):
    from .model import Tile
    for _ in range(12):
        game.tiles = [[Tile() for _ in range(SIZE)] for _ in range(SIZE)]
        try:
            return generate_island(game)
        except UnsuitableIsland:
            # Retry with the same seeded RNG stream; saves remain reproducible.
            continue
    raise ValueError("无法生成可探索的岛屿")


def landscape(rng, shape=0):
    """A continuous surface for drainage, plus the shared, terraced vertices."""
    phases = [rng.random() * math.tau for _ in range(4)]
    center = rng.uniform(27, 33), rng.uniform(27, 33)
    radii = rng.uniform(20, 25), rng.uniform(17, 23)
    if shape == 1:
        radii = 1.10*radii[0], .77*radii[1]
    rotation = rng.random() * math.tau
    amplitudes = [rng.uniform(.09, .19), rng.uniform(.07, .14),
                  rng.uniform(.04, .09), rng.uniform(.02, .06)]
    c, s = math.cos(rotation), math.sin(rotation)

    # A meandering valley runs between a main ridge and a lower, broken range.
    # Its axis, width, head and the positions of both crests vary independently
    # of the shoreline. The same field guides water across quantised flats.
    bearing = rng.random() * math.tau
    ca, sa = math.cos(bearing), math.sin(bearing)
    side = rng.choice((-1, 1))
    width = rng.uniform(.18, .32)
    ridge_center = rng.uniform(-.34, .2)
    ridge_span = rng.uniform(.36, .68)
    divide = rng.uniform(-.48, -.23)
    east = rng.uniform(.32, .48)
    west = rng.uniform(.29, .46)
    secondary = rng.uniform(1.15, 2.8)
    bend = rng.uniform(.09, .18)
    offset = rng.uniform(-.08, .08)
    wave = rng.uniform(5., 9.)
    phase = rng.random() * math.tau
    vertices = [[0] * (SIZE + 1) for _ in range(SIZE + 1)]
    levels = [[0.] * (SIZE + 1) for _ in range(SIZE + 1)]
    valleys = [[0.] * (SIZE + 1) for _ in range(SIZE + 1)]
    for x in range(3, SIZE-2):
        for y in range(3, SIZE-2):
            vx, vy = x - center[0], y - center[1]
            dx, dy = (vx * c - vy * s) / radii[0], (vx * s + vy * c) / radii[1]
            angle = math.atan2(dy, dx)
            edge = 1 + sum(a * math.sin(angle * (i + 2) + p)
                           for i, (a, p) in enumerate(zip(amplitudes, phases)))
            if shape == 1:  # Narrow waist between two wooded capes
                edge += .09 - .37*math.exp(-((dx-.04)/.23)**2)
            elif shape == 2:  # Deep sheltered bay
                edge -= .58*math.exp(-(dy/.31)**2)*max(0., min(1., 4*dx))
            elif shape == 3:  # Lobed coastline with long fingers
                edge += .16*math.cos(5*angle+phases[1]) + .055*math.sin(9*angle)
            depth = edge - math.hypot(dx, dy)
            if depth < .2:
                continue
            u, v = side * (dx*ca - dy*sa), dx*sa + dy*ca
            channel = offset + bend*math.sin(wave*v + phase) + .045*math.sin(14*v + phases[0])
            separation = abs(u - channel)
            valleys[x][y] = separation + max(0., divide-v)
            main = 2.87 * math.exp(-((u-east-.07*math.sin(7*v+phase))/width)**2
                                   - ((v-ridge_center)/ridge_span)**2)
            spur = secondary * math.exp(-((u+west+.09*math.sin(6*v+phases[2]))/.245)**2
                                        - ((v+ridge_center)/.51)**2)
            head = 2.25 * math.exp(-((v-divide)/.28)**2 - ((u-offset)/.43)**2)
            hills = .24*math.sin(10*u+5*v+phases[1]) + .17*math.cos(6*u-12*v+phases[3])
            cut = math.exp(-(separation/.16)**2) * min(1., max(0., 5*(v-divide)))
            rock = 1.58 + hills + max(main, spur, head) + .18*min(main+spur, head) - .66*cut
            # The sea bevels only the outer rim, leaving inland plains at sea's edge.
            level = min(1 + 8.5*(depth-.2), max(1.02, rock))
            levels[x][y] = level
            vertices[x][y] = min(3, int(level))
    return vertices, levels, valleys


def generate_island(game):
    rng = game.rng
    vertices, levels, valleys = landscape(rng, (game.seed ^ (game.seed >> 4)) % 4)
    # Opposite raised corners cannot be represented by the source tiles.
    # Lower one vertex globally, keeping the shared edge of every neighbor intact.
    for _ in range(16):
        changed = False
        for x in range(60):
            for y in range(60):
                indices = ((x, y + 1), (x, y), (x + 1, y), (x + 1, y + 1))
                heights = [vertices[a][b] for a, b in indices]
                low = min(heights)
                for a, b in indices:
                    if vertices[a][b] > low + 1:
                        vertices[a][b] = low + 1
                        changed = True
                heights = [vertices[a][b] - low for a, b in indices]
                if heights in ([1, 0, 1, 0], [0, 1, 0, 1]):
                    a, b = indices[heights.index(1)]
                    vertices[a][b] -= 1
                    changed = True
        if not changed:
            break
    from .model import CORNER_RISE
    patterns = {rise: kind for kind, rise in enumerate(CORNER_RISE)}
    for x in range(60):
        for y in range(60):
            values = [vertices[x][y + 1], vertices[x][y], vertices[x + 1][y], vertices[x + 1][y + 1]]
            low = min(values)
            t = game.tile(x, y)
            t.height = low
            shape = tuple(v - low for v in values)
            if shape not in patterns:
                raise UnsuitableIsland("山脊高差过大")
            t.kind = patterns[shape]
            t.art = 0 if low > 0 or t.kind else 1
            t.obj = -1 if t.art == 0 else 0
    for x in range(1, 59):
        for y in range(1, 59):
            t = game.tile(x, y)
            if t.art == 1 and any(game.tile(*p).art == 0 for p in game.neighbors(x, y)):
                t.art, t.obj = 2, -1
    if not any(t.height == 3 for col in game.tiles for t in col):
        raise UnsuitableIsland("没有完整的山顶")
    ocean = open_sea(game)
    mouth = make_river(game, levels, valleys, ocean)
    habitats.grow_lake(game)
    for x in range(1, 59):
        for y in range(1, 59):
            t = game.tile(x, y)
            if t.art not in (0, 4) or t.obj != -1:
                continue
            value = rng.random()
            region = habitats.zone(game.seed, x, y, t)
            trees = habitats.DENSITY[region]
            berry_limit = trees + (.10 if t.art == 4 else .05)
            if value < trees:
                t.obj = rng.choice((25, 26, 27, 28) if t.height <= 1 else (25, 27, 28))
            elif value < berry_limit:
                t.obj = 29
            elif value < berry_limit + .025 and t.kind == 0:
                t.obj = 34

    def berth(p):
        return p in ocean and p != mouth

    coast = [(x, y) for x in range(2, 58) for y in range(2, 58)
             if game.tile(x, y).art == 2 and game.tile(x, y).obj == -1
             and any(berth(p) for p in game.neighbors(x, y))]
    # A clear outward sea ray gives the arrival an actual ocean route.
    arrivals = []
    for p in coast:
        for sea in game.neighbors(*p):
            if not berth(sea):
                continue
            dx, dy = sea[0] - p[0], sea[1] - p[1]
            if all(not (0 <= sea[0] + dx * i < 60 and 0 <= sea[1] + dy * i < 60)
                   or game.tile(sea[0] + dx * i, sea[1] + dy * i).art == 1
                   for i in range(60)):
                arrivals.append((p, sea))
    if not arrivals:
        raise UnsuitableIsland("没有可登陆的沙滩")
    landing, sea = rng.choice(arrivals)
    game.x, game.y = map(float, landing)
    game.tile(*sea).obj = 36
    game.intro_wreck = list(sea)
    distant = [p for p in coast if math.dist(p, landing) > 16]
    if not distant:
        raise UnsuitableIsland("没有足够远的沉船位置")
    far = rng.choice(distant)
    sea = next(p for p in game.neighbors(*far) if berth(p))
    game.tile(*sea).obj = 37
    candidates = [p for p in coast if math.dist(p, landing) > 8
                  and any(game.walkable(*q, explored=False) for q in game.neighbors(*p))]
    for i in range(4):
        if not candidates:
            raise UnsuitableIsland("海滩没有足够的补给位置")
        p = rng.choice(candidates)
        candidates = [q for q in candidates if math.dist(p, q) > 6]
        game.tile(*p).cache = i
    free = [(x, y) for x in range(3, 57) for y in range(3, 57)
            if game.tile(x, y).art in (0, 4) and game.tile(x, y).obj == -1 and game.tile(x, y).kind == 0]
    if not free:
        raise UnsuitableIsland("没有可埋藏宝藏的空地")
    game.treasure = list(rng.choice(free))
    for p in game.neighbors(*landing):
        if game.tile(*p).art not in (1, LAKE) and game.tile(*p).obj == -1:
            game.tile(*p).obj = 29
            break
    thin_woods(game)
    connect_clearings(game)
    from .irrigation import reserve_bank
    garden = reserve_bank(game)
    if not garden:
        raise UnsuitableIsland("没有连片的河岸耕地")
    from .cinematics import reveal_intro
    reveal_intro(game)
    return garden


def thin_woods(game):
    """Keep small groves, with openings on banks, near camp and between crowns."""
    from .model import TREES
    from random import Random

    # A separate shuffle avoids a left-to-right bias and doesn't consume any
    # of the survival RNG. Retain the large, buildable trees first.
    rng = Random(game.seed ^ 0x5137)
    candidates = [(x, y) for x, column in enumerate(game.tiles)
                  for y, t in enumerate(column) if t.obj in TREES]
    rng.shuffle(candidates)
    candidates.sort(key=lambda p: game.tile(*p).obj != 34)
    kept = set()
    roots = {}
    counts = {}
    for x, y in candidates:
        tile = game.tile(x, y)
        near_camp = math.dist((x, y), game.position) <= 3
        windows = [(x-i, y-j) for i in range(3) for j in range(3)]
        limit = 3 if tile.art == 4 or near_camp else 4
        dense = any(counts.get(p, 0) >= limit for p in windows)
        square = any((x+u, y) in kept and (x, y+v) in kept and (x+u, y+v) in kept
                     for u in (-1, 1) for v in (-1, 1))
        # Break walls along both axes and along the two screen diagonals.
        wall = False
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            length = 1
            for sign in (-1, 1):
                u, v = x+sign*dx, y+sign*dy
                while (u, v) in kept:
                    length += 1
                    u, v = u+sign*dx, v+sign*dy
            if length > (2 if near_camp or tile.art == 4 else 3):
                wall = True
                break
        # Opposite edges on a slope can project on top of each other even
        # when the grid itself looks sparse. Protect the space between trunks.
        root = game.world_position(*game.tree_root(x, y))
        crowded = any(math.dist(root, roots[p]) < 21
                      for p in [(x+i, y+j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
                      if p in roots)
        if dense or square or wall or crowded:
            tile.obj = -1
            continue
        kept.add((x, y))
        roots[x, y] = root
        for p in windows:
            counts[p] = counts.get(p, 0) + 1


def connect_clearings(game):
    """Keep a continuous network of open ground even without using forest paths.

    Trunks and crates retain collision; this repairs generated bottlenecks rather
    than allowing the player to walk through objects or revealing the map.
    """
    from .model import TREES as trees
    start = game.position
    while True:
        queue = deque([start])
        reached = {start}
        while queue:
            for n in game.neighbors(*queue.popleft()):
                t = game.tile(*n)
                if n not in reached and t.art not in (1, 3, LAKE) and t.obj not in trees and t.cache < 0:
                    reached.add(n)
                    queue.append(n)
        goals = {(x, y) for x in range(60) for y in range(60)
                 if game.tile(x, y).art not in (1, 3, LAKE) and game.tile(x, y).obj not in trees
                 and game.tile(x, y).cache < 0} - reached
        if not goals:
            return
        # Multi-source 0/1 shortest path: open one minimal gap, then flood again.
        queue = deque(sorted(reached))
        parent = {p: None for p in reached}
        costs = {p: 0 for p in reached}
        end = None
        while queue:
            p = queue.popleft()
            if p in goals:
                end = p
                break
            for n in game.neighbors(*p):
                t = game.tile(*n)
                if t.art in (1, 3, LAKE) or t.cache >= 0:
                    continue
                step = int(t.obj in trees)
                cost = costs[p] + step
                if cost < costs.get(n, float('inf')):
                    costs[n], parent[n] = cost, p
                    (queue.append if step else queue.appendleft)(n)
        if end is None:
            raise UnsuitableIsland("陆地被海水分割")
        while end is not None:
            t = game.tile(*end)
            if t.obj in trees:
                t.obj = -1
            end = parent[end]


# In each downhill direction (west, north, east, south in grid coordinates)
# the sprite sheet has exactly one sloped stream, one spring and one mouth.
DOWNHILL = (2, 1, 4, 3)
SPRING = (18, 17, 15, 16)
MOUTH = (13, 14, 11, 12)  # indexed by the bank the stream came from
# The key follows the native frame order. Swap the ends to play it backwards.
BENDS = {(0, 2): 5, (1, 3): 6, (0, 3): 7, (1, 2): 8, (0, 1): 9, (3, 2): 10}
CHANNELS = {obj: ends for ends, obj in BENDS.items()}
CHANNELS.update({kind: ((d+2) % 4, d) for d, kind in enumerate(DOWNHILL)})
CHANNELS.update({obj: (None, d) for d, obj in enumerate(SPRING)})
CHANNELS.update({obj: (d, (d+2) % 4) for d, obj in enumerate(MOUTH)})


def flow(tile):
    """Entry and exit edges, including old sluice pieces on flat ground."""
    obj = tile.obj - 14 if 19 <= tile.obj <= 24 else tile.obj
    ends = CHANNELS.get(obj, (None, None))
    return ends[::-1] if 5 <= obj <= 10 and tile.reverse else ends


def restore_flow(game):
    """Repair only playback direction on ordered early Python streams."""
    path = game.river
    if not isinstance(path, list) or not 2 <= len(path) <= SIZE*SIZE:
        return
    if not all(isinstance(p, list) and len(p) == 2 and
               all(type(n) is int and 0 <= n < SIZE for n in p) for p in path):
        return
    source = game.tile(*path[0])
    if source.offset is not None or source.obj not in SPRING:
        return
    if not all(abs(a[0]-b[0]) + abs(a[1]-b[1]) == 1 for a, b in zip(path, path[1:])):
        return
    for current, following in zip(path, path[1:]):
        t = game.tile(*current)
        dx, dy = (b-a for a, b in zip(current, following))
        if t.offset is not None or not 1 <= t.obj <= 18:
            continue
        incoming, outgoing = CHANNELS[t.obj]
        direction = DIRECTIONS.index((dx, dy))
        if direction in (incoming, outgoing):
            t.reverse = 5 <= t.obj <= 10 and direction == incoming
    mouth = game.tile(*path[-1])
    if mouth.obj in MOUTH and mouth.offset is None:
        mouth.reverse = False


def river_tile(kind, incoming, outgoing):
    if incoming is None:
        return SPRING[outgoing], False
    if outgoing is None:
        return MOUTH[incoming], False
    if kind:
        return kind, False
    if (incoming, outgoing) in BENDS:
        return BENDS[incoming, outgoing], False
    return BENDS[outgoing, incoming], True


def open_sea(game):
    """Exclude solitary pools and bays cut off from the surrounding ocean."""
    ocean = {(0, 0)}
    queue = deque(ocean)
    while queue:
        for p in game.neighbors(*queue.popleft()):
            if p not in ocean and game.tile(*p).art == 1:
                ocean.add(p)
                queue.append(p)
    return ocean


def make_river(game, levels, valleys, ocean):
    """Drain the terrain backwards from valid outlets, then trace one spring."""
    def mean(field, x, y):
        return (field[x][y] + field[x+1][y] + field[x][y+1] + field[x+1][y+1]) * .25

    height, valley, friction = {}, {}, {}
    downstream, straight, costs, queue = {}, {}, {}, []
    for x, col in enumerate(game.tiles):
        for y, t in enumerate(col):
            if t.art == 1:
                continue
            p = x, y
            height[p] = mean(levels, x, y)
            valley[p] = mean(valleys, x, y)
            friction[p] = .84 + game.rng.random() * .64 + 5.5*valley[p]
            if t.art == 2:
                downstream[p], straight[p], costs[p] = None, 0, 0.
                queue.append((0., p))
    heapq.heapify(queue)
    while queue:
        cost, p = heapq.heappop(queue)
        if cost > costs[p]:
            continue
        lower = game.tile(*p)
        for direction, (dx, dy) in enumerate(DIRECTIONS):
            q = p[0]-dx, p[1]-dy
            if q not in height:
                continue
            upper = game.tile(*q)
            slope = DOWNHILL[direction]
            if upper.art == 2 or upper.height < lower.height:
                continue
            if lower.kind not in (0, slope) or upper.kind not in (0, slope):
                continue
            if lower.art == 2 and (p[0]+dx, p[1]+dy) not in ocean:
                continue
            # Within a rendered terrace, prefer hollows and avoid crossing
            # sub-tile divides. Flat ground is the only place a bend fits.
            uphill = max(0., height[p] - height[q])
            # On the flats, favour a few steps between turns. A long straight
            # course is still possible in a narrow pass with no alternative.
            turning = downstream[p] is not None and downstream[p] != (p[0]+dx, p[1]+dy)
            run = 1 if turning else straight[p] + 1
            turn_cost = .40 if turning and straight[p] == 1 else 0.
            next_cost = cost + friction[q] + uphill*6 + turn_cost + max(0, run-4)*.85
            if next_cost < costs.get(q, math.inf):
                costs[q], downstream[q], straight[q] = next_cost, p, run
                heapq.heappush(queue, (next_cost, q))

    best, best_score = [], -math.inf
    for source in downstream:
        tile = game.tile(*source)
        if tile.kind or tile.height < 2:
            continue
        path, p = [], source
        while p is not None:
            path.append(p)
            p = downstream[p]
        if len(path) < 10:
            continue
        # Prefer a high spring feeding a valley to a straight chute down
        # the nearest coastal face. Do not reward long, artificial detours.
        run = longest = 1
        for a, b, c in zip(path, path[1:], path[2:]):
            aligned = a[0] == c[0] or a[1] == c[1]
            run = run + 1 if aligned else 1
            longest = max(longest, run)
        first_drop = next(i for i, p in enumerate(path) if game.tile(*p).kind)
        if first_drop > 5:
            continue
        valley_floor = sum(game.tile(*p).height == 1 for p in path)
        score = (min(len(path), 22) * .65 + tile.height * 1.6
                 + min(valley_floor, 9)*.55 - max(0, first_drop-4)*1.2
                 - 24 * sum(valley[q] for q in path) / len(path)
                 - .95 * max(0, longest-5) + game.rng.random())
        # A drop towards the camera exposes the rock face behind the cascade.
        if any(game.tile(*q).kind in (3, 4) and game.tile(*q).height for q in path):
            score += 4.0
        if score > best_score:
            best, best_score = path, score
    if not best:
        raise UnsuitableIsland("山间没有通往海洋的溪流")
    for i, (x, y) in enumerate(best):
        t = game.tile(x, y)
        incoming = outgoing = None
        if i:
            u, v = best[i-1]
            incoming = DIRECTIONS.index((u-x, v-y))
        if i+1 < len(best):
            u, v = best[i+1]
            outgoing = DIRECTIONS.index((u-x, v-y))
        t.obj, t.reverse = river_tile(t.kind, incoming, outgoing)
    game.river = [list(p) for p in best]
    game.irrigate()
    x, y = best[-1]
    return 2*x - best[-2][0], 2*y - best[-2][1]
