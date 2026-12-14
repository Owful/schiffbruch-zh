"""Seeded island mesh and connected rivers using the original thirteen tiles."""
from collections import deque
import heapq
import math

SIZE = 60
DIRECTIONS = ((-1, 0), (0, -1), (1, 0), (0, 1))


class UnsuitableIsland(ValueError):
    pass


def generate(game):
    from .model import Tile
    for _ in range(12):
        game.tiles = [[Tile() for _ in range(SIZE)] for _ in range(SIZE)]
        try:
            generate_island(game)
            return
        except UnsuitableIsland:
            # Retry with the same seeded RNG stream; saves remain reproducible.
            continue
    raise ValueError("无法生成可探索的岛屿")


def generate_island(game):
    rng = game.rng
    phases = [rng.random() * math.tau for _ in range(4)]
    center = rng.uniform(27, 33), rng.uniform(27, 33)
    radii = rng.uniform(20, 25), rng.uniform(17, 23)
    rotation = rng.random() * math.tau
    amplitudes = [rng.uniform(.09, .19), rng.uniform(.07, .14),
                  rng.uniform(.04, .09), rng.uniform(.02, .06)]
    c, s = math.cos(rotation), math.sin(rotation)
    vertices = []
    for x in range(61):
        column = []
        for y in range(61):
            vx, vy = x - center[0], y - center[1]
            dx, dy = (vx * c - vy * s) / radii[0], (vx * s + vy * c) / radii[1]
            angle = math.atan2(dy, dx)
            radius = math.hypot(dx, dy)
            edge = 1 + sum(a * math.sin(angle * (i + 2) + p)
                           for i, (a, p) in enumerate(zip(amplitudes, phases)))
            height = max(0, min(3, math.floor((edge - radius) * 5)))
            column.append(height if 3 <= x <= 57 and 3 <= y <= 57 else 0)
        vertices.append(column)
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
    patterns = {}
    for kind, corners in enumerate(game.data["corners"]):
        base = game.data["corners"][0]
        pattern = tuple((base[i][1] - corners[i][1]) // 16 for i in range(4))
        patterns[pattern] = kind
    for x in range(60):
        for y in range(60):
            values = [vertices[x][y + 1], vertices[x][y], vertices[x + 1][y], vertices[x + 1][y + 1]]
            low = min(values)
            t = game.tile(x, y)
            t.height = low
            t.kind = patterns[tuple(v - low for v in values)]
            t.art = 0 if low > 0 or t.kind else 1
            t.obj = -1 if t.art == 0 else 0
    for x in range(1, 59):
        for y in range(1, 59):
            t = game.tile(x, y)
            if t.art == 1 and any(game.tile(*p).art == 0 for p in game.neighbors(x, y)):
                t.art, t.obj = 2, -1
    make_river(game)
    for x in range(1, 59):
        for y in range(1, 59):
            t = game.tile(x, y)
            if t.art not in (0, 4) or t.obj != -1:
                continue
            value = rng.random()
            if value < .24:
                t.obj = rng.choice((25, 26, 27, 28))
            elif value < .29:
                t.obj = 29
            elif value < .31 and t.kind == 0:
                t.obj = 34
    coast = [(x, y) for x in range(2, 58) for y in range(2, 58)
             if game.tile(x, y).art == 2 and any(game.tile(*p).art == 1 for p in game.neighbors(x, y))]
    # A clear outward sea ray gives the arrival an actual ocean route.
    arrivals = []
    for p in coast:
        for sea in game.neighbors(*p):
            dx, dy = sea[0] - p[0], sea[1] - p[1]
            if all(not (0 <= sea[0] + dx * i < 60 and 0 <= sea[1] + dy * i < 60)
                   or game.tile(sea[0] + dx * i, sea[1] + dy * i).art == 1
                   for i in range(60)):
                arrivals.append((p, sea))
    landing, sea = rng.choice(arrivals)
    game.x, game.y = map(float, landing)
    game.tile(*sea).obj = 36
    game.intro_wreck = list(sea)
    far = rng.choice([p for p in coast if math.dist(p, landing) > 16])
    sea = next(p for p in game.neighbors(*far) if game.tile(*p).art == 1)
    game.tile(*sea).obj = 37
    candidates = [p for p in coast if math.dist(p, landing) > 8 and game.tile(*p).obj == -1]
    for i in range(4):
        p = rng.choice(candidates)
        candidates = [q for q in candidates if math.dist(p, q) > 6]
        game.tile(*p).cache = i
    free = [(x, y) for x in range(3, 57) for y in range(3, 57)
            if game.tile(x, y).art in (0, 4) and game.tile(x, y).obj == -1 and game.tile(x, y).kind == 0]
    game.treasure = list(rng.choice(free))
    for p in game.neighbors(*landing):
        if game.tile(*p).art != 1 and game.tile(*p).obj == -1:
            game.tile(*p).obj = 29
            break
    connect_clearings(game)
    from .cinematics import reveal_intro
    reveal_intro(game)


def connect_clearings(game):
    """Open the smallest forest gaps needed to join all open island ground.

    Trunks and crates retain collision; this repairs generated bottlenecks rather
    than allowing the player to walk through objects or revealing the map.
    """
    trees = (25, 26, 27, 28, 34)
    start = game.position
    while True:
        queue = deque([start])
        reached = {start}
        while queue:
            for n in game.neighbors(*queue.popleft()):
                t = game.tile(*n)
                if n not in reached and t.art not in (1, 3) and t.obj not in trees and t.cache < 0:
                    reached.add(n)
                    queue.append(n)
        goals = {(x, y) for x in range(60) for y in range(60)
                 if game.tile(x, y).art not in (1, 3) and game.tile(x, y).obj not in trees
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
                if t.art in (1, 3) or t.cache >= 0:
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


def make_river(game):
    candidates = [(x, y) for x in range(3, 57) for y in range(3, 57)
                  if game.tile(x, y).kind == 0 and game.tile(x, y).height >= 2]
    game.rng.shuffle(candidates)
    best = []
    for source in candidates[:24]:
        queue = [(0, source)]
        costs, parent = {source: 0}, {source: None}
        goal = None
        while queue:
            cost, p = heapq.heappop(queue)
            if cost > costs[p]:
                continue
            t = game.tile(*p)
            if t.art == 2:
                goal = p
                break
            for index, (dx, dy) in enumerate(DIRECTIONS):
                n = p[0] + dx, p[1] + dy
                if not 1 <= n[0] < 59 or not 1 <= n[1] < 59:
                    continue
                other = game.tile(*n)
                slope = (2, 1, 4, 3)[index]
                if t.kind not in (0, slope) or other.kind not in (0, slope) or other.height > t.height or other.art == 1:
                    continue
                new_cost = cost + 1 + ((n[0] * 29 + n[1] * 71 + game.seed) % 7) / 12
                if new_cost < costs.get(n, float("inf")):
                    costs[n], parent[n] = new_cost, p
                    heapq.heappush(queue, (new_cost, n))
        path = []
        while goal is not None:
            path.append(goal)
            goal = parent[goal]
        path.reverse()
        if len(path) > len(best):
            best = path
    if len(best) < 2:
        raise UnsuitableIsland("无法生成连通淡水河流")
    curves = {frozenset((0, 2)): 5, frozenset((1, 3)): 6,
              frozenset((0, 3)): 7, frozenset((1, 2)): 8,
              frozenset((0, 1)): 9, frozenset((2, 3)): 10}
    for i, p in enumerate(best):
        t = game.tile(*p)
        previous = best[max(0, i - 1)]
        following = best[min(len(best) - 1, i + 1)]
        incoming = DIRECTIONS.index((previous[0] - p[0], previous[1] - p[1])) if i else None
        outgoing = DIRECTIONS.index((following[0] - p[0], following[1] - p[1])) if i < len(best) - 1 else None
        if i == 0:
            t.obj = (18, 17, 15, 16)[outgoing]
        elif i == len(best) - 1:
            t.obj = (13, 14, 11, 12)[incoming]
        elif t.kind:
            t.obj = t.kind
        else:
            t.obj = curves[frozenset((incoming, outgoing))]
        t.reverse = incoming in (2, 3)
        for n in [p, *game.neighbors(*p)]:
            if game.tile(*n).art == 0:
                game.tile(*n).art = 4
    game.river = [list(p) for p in best]
