"""Simulation, commands and saves. This module has no display dependencies."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
import json
import heapq
import math
from pathlib import Path
import random
from . import beacon, critters, ecology, forage, seasons, timing, waters, garden, botany, fuel, encounters, rhythm, fishing, handfish, fishtrack, rescue

DATA = json.loads(Path(__file__).with_name("data.json").read_text(encoding="utf-8"))
C = DATA["constants"]
SIZE = 60
LAKE = 5  # Fresh water on a level inland shelf, separate from the navigable sea.
TIMBER = (25, 26, 27, 28)
FIREPITS = (35, 46)
TREES = (*TIMBER, 34)
TRUNKS = (*TREES, 43, 44, 45)  # ladder, platform and roof keep the same tree
MATERIALS = forage.MATERIALS
# Recipes follow the native version, including prerequisites.
TOOLS = ["ROHAXT", "ROHEGGE", "ROHANGEL", "ROHSCHLEUDER", "ROHHAMMER",
         "ROHSCHAUFEL", "ROHSTREICHHOLZ"]
NAMES = {C[key]: name for key, name in zip(TOOLS, DATA["voices"]["tools"][:7])}
NAMES.update(forage.NAMES)
NAMES.update({180: "水壶", 181: "绷带", C["ROHFERNROHR"]: "望远镜", C["ROHKARTE"]: "藏宝图"})
BUILDINGS = dict(enumerate(DATA["voices"]["projects"], 38))
BUILD_WORK = 3*timing.STAGE_WORK
RECIPES = {
    C["ROHAXT"]: ({143: 1, 145: 1}, None),
    C["ROHEGGE"]: ({143: 1, 145: 1}, C["ROHAXT"]),
    C["ROHANGEL"]: ({143: 1, 149: 1}, None),
    C["ROHSCHLEUDER"]: ({145: 1, 149: 1}, None),
    C["ROHHAMMER"]: ({143: 2, 145: 2, 149: 1}, C["ROHAXT"]),
    C["ROHSCHAUFEL"]: ({144: 1, 143: 2, 149: 1}, C["ROHAXT"]),
    C["ROHSTREICHHOLZ"]: ({143: 2, 145: 2, 147: 1, 149: 1}, C["ROHAXT"]),
    180: ({147: 2, 149: 2}, None), 181: ({147: 3, 149: 1}, None),
    **{i:(costs,None) for i,costs in forage.RECIPES.items()},
}


# Tile corners run west, north, east, south in screen space. The height
# increment in the original artwork is 16 pixels, unrelated to zoom.
CORNER_RISE = tuple(tuple((base[1]-p[1]) // 16 for base, p in zip(DATA["corners"][0], corners))
                    for corners in DATA["corners"])
# The source tiles overlap their neighbours by a pixel. Use shared vertices
# for the terrain, selection outline and pointer instead of the sprite bounds.
FOOTPRINT = ((-28, 0), (0, -14), (28, 0), (0, 14))
TILE_SHAPES = tuple(tuple((x, y - 16 * rise) for (x, y), rise in zip(FOOTPRINT, heights))
                    for heights in CORNER_RISE)


def craft_seconds(product):
    if product in (C["ROHHAMMER"],C["ROHSCHAUFEL"],C["ROHSTREICHHOLZ"]):
        return 8.
    if product in (forage.TORCH, forage.MARK, forage.KINDLING):
        return 3.5
    if product in forage.STACK:
        return 2.25
    if product==181:
        return 3.5
    if product==180:
        return 5.
    return 5.5 if product in forage.RECIPES else 6.5


def variation(seed, x, y):
    z = seed ^ (x*501125321) ^ (y*1136930381)
    z = ((z ^ (z >> 16))*0x45d9f3b) & 0xffffffff
    return (z ^ (z >> 16)) & 0xffff


def project(x, y, height=0):
    return 1679 + 28 * (x - y), 29 + 14 * (x + y) - 16 * height


def unproject(x, y):
    a, b = (x - 1679) / 28, (y - 29) / 14
    return (a + b) / 2, (b - a) / 2


@dataclass
class Tile:
    art: int = 1
    kind: int = 0
    height: int = 0
    obj: int = 0
    seen: bool = False
    phase: float = 0
    remaining: dict[int, int] = field(default_factory=dict)
    work: float = 0
    fuel: float = 0
    fire_id: int = 0
    blend: dict = field(default_factory=dict)
    wear: int = 0
    fallow: bool = False
    cache: int = -1
    crop: float = 0
    reverse: bool = False
    offset: list[int] | None = None

    @property
    def unfinished(self):
        return 38 <= self.obj <= 46 and bool(self.remaining or self.work > 0)


@dataclass
class Job:
    name: str
    target: tuple[int, int]
    duration: float
    product: int = -1
    elapsed: float = 0
    aim: tuple[float,float] | None = None
    hit: bool | None = None
    variant: int = 0
    grade: int = 0
    attempted: bool = False
    stop: float = -1.
    mix: dict = field(default_factory=dict)
    level: int = 0
    duel: dict = field(default_factory=dict)
    beats: list | None = None


@dataclass
class Journal:
    events: list[str] = field(default_factory=list)
    loot: dict[int, int] = field(default_factory=dict)
    made: list[int] = field(default_factory=list)
    worked: list[int] = field(default_factory=list)
    finished: list[int] = field(default_factory=list)
    gathered: int = 0

    def mark(self, event):
        if event not in self.events:
            self.events.append(event)

    def voice(self, group, day):
        lines = DATA["voices"][group]
        salt = sum(map(ord, group)) + sum(self.loot.values())
        return lines[(day - 1 + (day - 1) // len(lines) + salt) % len(lines)]

    def summary(self, game):
        lines = []
        if "reply" in self.events:
            lines.append("我回了四下灯。海那头也有人在数。好久没跟人说过这么长的一句话了。")
        elif "smoke" in self.events:
            lines.append("白烟飘过了礁石。今晚睡前，得留一把干叶子在手边。")
        elif "bay" in self.events:
            lines.append("绕了岛一圈，才看出两排白浪中间少了一截。我把那道缺口画了三遍。")
        elif "sighting" in self.events:
            lines.append({2:"换了一面山坡。望远镜里那排黑牙，退潮才肯露出来。",
                          3:"本来只画了一排礁石。今天铅笔短了一截，海图上又多了一排。"
                          }.get(len(game.observations),"从山上望下去，海面有条白线一直不动。船撞上的，大概就是它。"))
        if "handfish" in self.events:
            lines.append("一双手当渔网，十根手指头今天总算商量好了往哪边合。")
        elif "swim" in self.events:
            lines.append(("今天游了一圈。上岸才发现，鞋里还装着半桶水。","原来在水里，连自己的影子也得学会游泳。")[game.day%2])
        if "plant" in self.events:
            lines.append(("给一株植物搬了家。拍实最后一把土的时候，忽然有点盼明天。","今天替一团根找到了新住处。等我走了，它还会在这儿长。")[game.day%2])
        if "orchard" in self.events:
            lines.append(("本来只想摇一根树枝，树却请我吃了水果。还好没用脑袋接。",
                          "今天蹲在树下等果子，有一颗正好掉进手心。我跟这棵树算是认识了。")[game.day%2])
        if "beacon" in self.events:
            lines.append("天黑以后，我故意沿海滩多走了一段。回头一看，那盏灯真的在等我。")
        scraps = [part[3] for i,part in enumerate(beacon.PARTS) if f"lamp{i}" in self.events]
        lines.extend(scraps)
        if "moonflower" in self.events and "lantern" in self.events:
            lines.append("摘花的时候，我给它照了会儿月亮。回去的路上，换它给我照路了。")
        elif "moonflower" in self.events:
            lines.append("白天看着只是棵药草，夜里居然开出了小灯。摸黑采的，倒是它先看见了我。")
        elif "lantern" in self.events:
            lines.append("把月露花稳稳扣在贝壳里。现在每走一步，都有一小块夜色跟着我亮起来。")
        elif (game.day-1)%seasons.DAYS==0 and game.minute>=seasons.BEDTIME:
            lines.append(seasons.YEAR[game.season].journal)
        lines.extend(line for name,line in critters.NOTES.items() if "catch"+name in self.events)
        if "gather" in self.events:
            count = self.gathered
            if count:
                lines.append((f"捡了{count}份材料。明天要是还走这条路，我大概能认出每一块石头。",
                              f"出门前想着随便走走，回来的时候手里多了{count}份材料。我的腰申请明天改去钓鱼。",
                              f"一路低头捡了{count}份东西。差点忘了，抬头还有这么好看的晚霞。")[game.day%3])
        for i,line in forage.NOTES.items():
            if f"story{i}" in self.events:
                lines.append(line)
        for event in ("explore", "cache", "search", "wood"):
            if event=="cache" and scraps:
                continue
            if event in self.events and not (event == "search" and "cache" in self.events):
                line = self.voice(event, game.day)
                if event == "wood" and self.loot.get(144):
                    line += f"今天入包的原木一共{self.loot[144]}根。"
                lines.append(line)
        if self.made:
            names = "、".join(NAMES[i] for i in dict.fromkeys(self.made))
            lines.append(self.voice("craft", game.day).replace("{items}", names))
        for values, group in ((self.finished, "finish"), (self.worked, "build")):
            names = [BUILDINGS[i] for i in set(values) if group == "finish" or i not in self.finished]
            if names:
                lines.append(self.voice(group, game.day).replace("{items}", "、".join(names)))
        if "food" in self.events and "water" in self.events:
            lines.append(self.voice("both", game.day))
        else:
            for event in ("food", "water"):
                if event in self.events:
                    lines.append(self.voice(event, game.day))
        for event in ("care", "fill", "fish", "hunt", "light", "feed"):
            if event in self.events:
                lines.append(self.voice(event, game.day))
        rare = [NAMES[item] for item in (C["ROHFERNROHR"], C["ROHKARTE"]) if self.loot.get(item, 0)]
        if rare:
            lines.append("今天还找到了" + "和".join(rare) + "。岛上原来真的会藏点让我眼睛一亮的东西。")
        return lines or [self.voice("quiet", game.day)]

    def closing(self, game):
        lead = ""
        if game.health <= 35:
            lead = "今天有点透支，明天先照顾好伤口和吃喝。"
        elif game.water < 50:
            lead = "明天先去补水。嗓子不同意我再拿毅力解渴。"
        elif game.food < 50:
            lead = "明天先找吃的。肚子已经提前报了名。"
        elif set(self.worked) - set(self.finished):
            lead = "没收尾的工程还在，明天接着来，不必把今天推倒重做。"
        elif game.weather and game.season==seasons.WINTER:
            lead = "雪把脚印都收走了。明早出门，又是第一个来这座岛的人。"
        elif game.weather:
            lead = "风雨今天挺有存在感。我不跟天气争最后一句。"
        shelter = game.shelter()
        group = "tent" if shelter == 39 else "house" if shelter == 45 else "outside"
        return lead + self.voice(group, game.day) + DATA["voices"]["lines"][(game.day - 1) * 7 % 24]


class Game:
    """One self-contained simulation, advanced only by the main clock."""

    def __init__(self, seed=None, *, generate=True):
        self.data = DATA
        self.seed = random.randrange(2**31) if seed is None else seed
        self.rng = random.Random(self.seed)
        self.tiles = []
        self.x = self.y = 30.0
        self.inventory = {}
        self.finds, self.regrow, self.memories = {}, {}, []
        self.animals, self.catches = {}, {}
        self.sneaking = False
        self.search_count = 0
        self.torch = 0.
        self.patches,self.roots,self.cultivars = {},{},{}
        self.water = self.food = self.health = 100.0
        self.day, self.minute = 1, 0.0
        self.start_season = seasons.SPRING
        self.stored_water = self.bandages = 0
        self.waterskin = self.boating = False
        self.canoe_heading = 0
        self.plant = None
        self.swimming,self.stamina,self.returning = 0,100.,False
        self.fish_gone,self.lake_bed,self.flowers = {},set(),set()
        self.signal = 0.0
        self.surveyed = False
        self.observations = []
        self.rechart = False
        self.sighting = self.bay = self.smoke_source = None
        self.smoke = 0.
        self.pulling = False
        self.lamp_parts = []
        self.lamp_site = None
        self.journal = Journal()
        self.route = []
        self.job = self.queued = None
        self.notice = ""
        self.notice_time = 0
        self.audio_events = []
        self.rare,self.spark = None,0.
        self.plants,self.piles,self.growth_time = {},{},0.
        self.state = "intro"
        self.state_time = 0.0
        self.low_warning = False
        self.last_chance = False
        self.night_health_applied = False
        self.next_fire = 1
        self.rescue = None
        self.cinematic = None
        self.dusk_spoken = False
        self.dusk_wait = 0.0
        self.dusk_notice = False
        self.changed = 0
        if generate:
            self._generate()

    @property
    def position(self):
        return round(self.x), round(self.y)

    @property
    def season(self):
        return seasons.index(self.day,self.start_season)

    @property
    def weather(self):
        return seasons.weather(self.day,self.start_season)

    @property
    def weather_name(self):
        return seasons.forecast(self.day,self.start_season)

    def tile(self, x, y):
        return self.tiles[x][y]

    def tree_root(self, x, y):
        """Place the trunk to one side of the path through the cell centre.

        Both the sprite and collision use these grid coordinates. Deriving the
        offset from the cell keeps saved positions stable without consuming RNG.
        """
        h = ((x * 73856093) ^ (y * 19349663) ^ self.seed) * 2654435761
        side = 1 if h & 0x10000 else -1
        shift = .21 + ((h >> 12) & 3) * .01
        return x + side * shift, y - side * shift

    def trunk_bounds(self, x, y):
        if (x,y)==self.lamp_site:
            # Like a tree, the lamp occupies just one corner of a walkable tile.
            u,v = self.find_root((x,y),-1)
            return u-.115,u+.115,v-.115,v+.115
        obj = self.tile(x, y).obj
        if obj not in TRUNKS:
            return None
        u, v = self.tree_root(x, y)
        r = .125 if obj in TIMBER else .15
        return u-r, u+r, v-r, v+r

    def bush_root(self,x,y):
        """Keep berries reachable at the edge of the tile, including old saves."""
        t = self.tile(x,y)
        if t.offset is not None:
            wx,wy = project(x,y,t.height)
            ox,oy = t.offset
            return wx-27+ox+10, wy-29+oy+8
        return self.world_position(*self.tree_root(x,y))

    def trunk_in_way(self, nx, ny):
        """Check the whole footstep in ground space, independent of zoom/slope."""
        start, end = self.position, (round(nx), round(ny))
        for x in range(min(start[0], end[0]), max(start[0], end[0])+1):
            for y in range(min(start[1], end[1]), max(start[1], end[1])+1):
                bounds = self.trunk_bounds(x, y)
                if bounds is None:
                    continue
                left, right, top, bottom = bounds
                # An imported save or a dismantled treehouse can put the
                # traveller inside the new footprint. Allow a clear exit.
                if left < self.x < right and top < self.y < bottom:
                    continue
                enter, leave = 0., 1.
                for p, q, lo, hi in ((self.x, nx, left, right), (self.y, ny, top, bottom)):
                    if p == q:
                        if p <= lo or p >= hi:
                            break
                    else:
                        a, b = (lo-p)/(q-p), (hi-p)/(q-p)
                        enter, leave = max(enter, min(a, b)), min(leave, max(a, b))
                        if enter >= leave:
                            break
                else:
                    return True
        return False

    def elevation(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        tx, ty = round(x), round(y)
        t = self.tile(tx, ty)
        h = CORNER_RISE[t.kind]
        u, v = x - tx + .5, y - ty + .5
        elevation = h[1] * (1 - u) * (1 - v) + h[2] * u * (1 - v) + h[0] * (1 - u) * v + h[3] * u * v
        return t.height + elevation

    def world_position(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        return project(x, y, self.elevation(x, y))

    def fire_rate(self,tile=None):
        wind = (.15, .4, .8)[self.weather]
        wind += ((self.day * 7 + int(self.minute // 60) * 3) % 5) * .035
        return (1 + .5 * wind + (0, .35, .7)[self.weather]) * (fuel.profile(tile.blend).rate if tile else 1)

    def polygon(self, x, y):
        t = self.tile(x, y)
        wx, wy = project(x, y, t.height)
        return [(wx + px, wy + py) for px, py in TILE_SHAPES[t.kind]]

    def known_route(self):
        """The visible prefix ends at the first unrevealed tile."""
        for pos in self.route:
            if not self.tile(*pos).seen:
                break
            yield pos

    def neighbors(self, x, y):
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < SIZE and 0 <= ny < SIZE:
                yield nx, ny

    def _generate(self):
        from .terrain import generate
        reserved = generate(self)
        forage.seed_finds(self, reserved=reserved)
        critters.populate(self)
        self.lake_bed = waters.basin(self)
        garden.seed(self)
        botany.seed(self)

    def find_at(self,p):
        item = self.finds.get(p)
        if not item or self.regrow.get(p,0) > self.day:
            return None
        t = self.tile(*p)
        if t.seen and t.obj == -1 and t.cache < 0 and (t.art in (0,2,4) or item==forage.WOODPILE):
            return item

    def find_root(self, p, item):
        """One ground location for the map, both approach paths and the hand."""
        if item == forage.WOODPILE:
            u,v = self.tree_root(*p)
        else:
            x,y = p
            shift = -.22 if variation(self.seed,x,y) % 2 else .22
            u,v = x+shift,y-shift
        return max(0,u),max(0,v)

    def pickup_spots(self, p, item):
        # 8 island pixels either side of the object. Both soles stay inside
        # the same clear cell. Project each foot separately on sloping land.
        u, v = self.find_root(p,item)
        spots = [(u+d,v-d) for d in (-8/56,8/56) if u+d>=0 and v-d>=0]
        return spots or [(u+8/28,v)]  # Only possible at the outer corner (0,0).

    def pickup_aim(self, p, item, route):
        start = route[-2] if len(route)>1 else (self.x,self.y)
        return min(self.pickup_spots(p,item),
                   key=lambda point: math.dist(project(*start),project(*point)))

    def approaching_pickup(self):
        return (self.job is not None and self.job.name in ("gather","beacon")
                and (self.x,self.y) != self.job.aim)

    def fire_tool(self):
        return self.own(C["ROHSTREICHHOLZ"]) or self.own(forage.STRIKER)

    def ingredients(self,product):
        if product==forage.GRILLED and self.own(forage.SILVER):
            return {forage.SILVER:1}
        return RECIPES[product][0]

    def craft_full(self,product):
        if product == 180:
            return self.waterskin
        if product == 181:
            return self.bandages >= 3
        return product not in forage.STACK and self.own(product)

    def reveal(self, radius=1, record=True, center=None):
        cx, cy = self.position if center is None else tuple(round(v) for v in center)
        found = False
        for x in range(max(0, cx - radius), min(SIZE, cx + radius + 1)):
            for y in range(max(0, cy - radius), min(SIZE, cy + radius + 1)):
                if not self.tile(x, y).seen:
                    self.tile(x, y).seen = True
                    found = True
        if found:
            self.changed += 1
            if record:
                self.journal.mark("explore")

    def notify(self, message):
        self.notice, self.notice_time = message, 5.0

    def own(self, item):
        return self.inventory.get(item, 0) > 0

    def gain(self, item, amount):
        if item in (*forage.STORY,forage.SILVER,forage.PEARL,forage.HARDWOOD,forage.MOON,C["ROHFERNROHR"],C["ROHKARTE"]):
            self.rare,self.spark = item,2.65
            self.audio_events.append("prize.ogg")
        self.inventory[item] = self.inventory.get(item, 0) + amount
        self.journal.loot[item] = self.journal.loot.get(item, 0) + amount

    def walkable(self, x, y, *, explored=True):
        if not (0 <= x < SIZE and 0 <= y < SIZE):
            return False
        t = self.tile(x, y)
        if explored and not t.seen:
            return False
        if self.swimming:
            return t.art==self.swimming and t.obj in (-1,0)
        if self.boating:
            return t.art == 1 and t.obj not in (36, 37, 40)
        return t.art not in (1, 3, LAKE) and t.cache < 0 and t.obj not in FIREPITS

    def lake_shore(self, target):
        """The player can click anywhere on the visible part of a lake."""
        queue = deque([target])
        water, banks = {target}, set()
        while queue:
            for p in self.neighbors(*queue.popleft()):
                tile = self.tile(*p)
                if not tile.seen or p in water:
                    continue
                if tile.art == LAKE:
                    water.add(p)
                    queue.append(p)
                elif self.walkable(*p):
                    banks.add(p)
        return banks

    def path(self, target, adjacent=False, *, known_only=False):
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return None
        start = self.position
        goals = set(self.neighbors(*target)) if adjacent else {target}
        if adjacent and not self.swimming and self.tile(*target).art == LAKE:
            goals = self.lake_shore(target)
        goals = {p for p in goals if self.walkable(*p, explored=False) or p == start}
        if not goals:
            return None
        queue, parent = deque([start]), {start: None}
        finish = None
        while queue:
            p = queue.popleft()
            if p in goals:
                finish = p
                break
            for n in self.neighbors(*p):
                if n not in parent and self.walkable(*n):
                    parent[n] = p
                    queue.append(n)
        if finish is None and known_only:
            return None
        if finish is None:
            # A visible destination can sit beyond the corner of the revealed
            # area. Permit a real detour through fog, uncovering it only as the
            # character walks. Prefer known ground; never cross a trunk or sea.
            queue = [(0, start)]
            costs, parent = {start: 0}, {start: None}
            while queue:
                cost, p = heapq.heappop(queue)
                if cost != costs[p]:
                    continue
                if p in goals:
                    finish = p
                    break
                for n in self.neighbors(*p):
                    if not self.walkable(*n, explored=False):
                        continue
                    new_cost = cost + (1 if self.tile(*n).seen else 1.35)
                    if new_cost < costs.get(n, float('inf')):
                        costs[n], parent[n] = new_cost, p
                        heapq.heappush(queue, (new_cost, n))
            if finish is None:
                return None
        route = []
        while finish != start:
            route.append(finish)
            finish = parent[finish]
        return list(reversed(route))

    def cancel(self):
        if self.returning or self.state not in ("play", "intro", "critical"):
            return
        # A command may interrupt the lift, but not undo a resolved catch.
        if ((handfish.active(self.job) and handfish.mode(self.job)=="done") or
                (fishtrack.active(self.job) and self.job.duel["resolved"])):
            self.complete()
        self.route.clear()
        self.job = self.queued = None

    def clear_old_firepit(self):
        """Earlier versions saved the survivor in, or en route through, a fire."""
        if self.boating or self.state not in ("play","night","critical","rescue_walk"):
            return
        here = self.position
        building = self.job and self.job.name=="build" and self.job.product==46
        if self.tile(*here).obj in FIREPITS or (building and self.job.target==here):
            choices = [p for p in self.neighbors(*here) if self.walkable(*p,explored=False)]
            if not choices:
                # A legacy camp surrounded by water or buildings.
                choices = [(x,y) for x in range(SIZE) for y in range(SIZE)
                           if self.walkable(x,y,explored=False)]
            if not choices:
                return
            self.x,self.y = min(choices,key=lambda p:(math.dist(here,p),not self.tile(*p).seen))
            self.tile(self.x,self.y).seen = True
        old_build = (self.route and self.queued and self.queued.name=="build"
                     and self.queued.product==46 and self.queued.target==self.route[-1])
        if self.route and (self.position != here or old_build
                           or any(self.tile(*p).obj in FIREPITS for p in self.route)):
            end = self.route[-1]
            beside = self.tile(*end).obj in FIREPITS or bool(old_build)
            route = self.path(end,adjacent=beside)
            if route is None:
                self.route,self.queued = [],None
            else:
                self.route = route

    def finish_intro(self):
        if self.state != "intro":
            return
        from .cinematics import reveal_intro, intro_frame
        hx,hy = intro_frame(self)["heading"]
        self.tile(*self.intro_wreck).reverse = hx!=hy
        reveal_intro(self, complete=True)
        self.state, self.state_time = "play", 0

    def move_to(self, target):
        if self.state != "play" or self.minute >= seasons.BEDTIME:
            return
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return
        t = self.tile(*target)
        if self.returning:
            return
        if self.swimming:
            if t.art!=self.swimming:
                return waters.home(self,target)
            route = self.path(target,known_only=True)
            if route is None:
                self.notify("前方水路不通。")
                return
            self.cancel()
            self.route = route
            return
        # Trees have a passable centre. Crates, wrecks and boats still require
        # approaching from a neighbouring tile.
        adjacent = (t.obj in (36, 37, *FIREPITS) or t.cache >= 0 or t.art == LAKE
                    or self.boating and t.art != 1 or t.art == 1 and t.obj == 40)
        route = self.path(target, adjacent=adjacent)
        if route is None:
            self.notify("选择「下水游泳」或乘独木舟出海。" if not self.boating and t.art == 1
                        else "请选择靠海的空地上岸。" if self.boating else "周围没有可通行的路。")
            return
        self.cancel()
        self.route = route

    def aim_canoe(self,dx,dy):
        # Grid deltas into the island's ground plane, before vertical foreshortening.
        if abs(dx)+abs(dy)>1e-8:
            self.canoe_heading = round(math.degrees(math.atan2(dx+dy,dx-dy)))%360

    def keyboard(self, dx, dy, dt):
        if self.state != "play" or self.minute >= seasons.BEDTIME or self.returning or not (dx or dy):
            return False
        self.cancel()
        length = math.hypot(dx, dy)
        speed = 30 if self.swimming else 19 if self.sneaking and not self.boating else 42
        wx, wy = dx / length * speed * dt, dy / length * speed * dt
        gx, gy = (wx / 28 + wy / 14) / 2, (wy / 14 - wx / 28) / 2
        moved = False
        for ax, ay in ((gx, gy), (gx, 0), (0, gy)):
            if not (ax or ay):
                continue
            # Projecting the slide onto one grid axis can otherwise make
            # diagonal wall sliding faster than walking on open ground.
            travel = math.hypot((ax-ay)*28, (ax+ay)*14)
            if travel > speed*dt and travel:
                ax, ay = ax * speed*dt / travel, ay * speed*dt / travel
            nx, ny = self.x + ax, self.y + ay
            cell = round(nx), round(ny)
            if cell[0] != self.position[0] and cell[1] != self.position[1]:
                if not (self.walkable(cell[0], self.position[1]) and self.walkable(self.position[0], cell[1])):
                    continue
            if 0 <= nx < SIZE - .5 and 0 <= ny < SIZE - .5 and self.walkable(*cell):
                if not (self.boating or self.swimming) and self.trunk_in_way(nx, ny):
                    continue
                if self.boating:
                    self.aim_canoe(ax,ay)
                self.x, self.y = nx, ny
                moved = True
                break
        if moved:
            self.reveal(2 if self.own(C["ROHFERNROHR"]) else 1)
        return moved

    def shortage(self, costs):
        return "、".join(f"{NAMES.get(i, str(i))}缺{n - self.inventory.get(i, 0)}"
                        for i, n in costs.items() if self.inventory.get(i, 0) < n)

    def _arrive(self,task):
        t = self.tile(*task.target)
        cooking = task.name=="craft" and task.product in forage.COOKING
        if cooking or task.name in ("warm","snuff","feed"):
            if t.obj!=35 or t.fuel<=0 or task.target not in self.neighbors(*self.position):
                self.notify("篝火已经熄灭或离得太远，背包里的东西还在。")
                return
        if task.name in ("inspect","search") and t.obj in (36,37):
            if task.target not in self.neighbors(*self.position):
                self.notify("再靠近一些才能打捞。")
                return
            if self.swimming and not waters.time_to_search(self,task.duration):
                self.notify("体力不够打捞再游回去，休息后再来，或划独木舟靠近。")
                return
        self.job = task
        if task.name=="catch":
            critters.aim(self,task)

    def request(self, action, target=None, product=-1, *, mix=None):
        if target is not None and not (0<=target[0]<SIZE and 0<=target[1]<SIZE):
            return False
        if self.state != "play" or self.minute >= seasons.BEDTIME:
            return False
        if self.returning:
            return False
        if action=="salvage":
            if target is None:
                target = encounters.nearby_wreck(self)
            if not target or self.tile(*target).obj not in (36,37):
                return False
            action = "search"
        if self.swimming and not (self.swimming==1 and action in ("inspect","search")
                                  and target and self.tile(*target).obj in (36,37)):
            if action=="scoop":
                return waters.scoop(self,target)
            if action=="ashore":
                return waters.home(self)
            self.notify("先游回岸边再做这件事。")
            return False
        if action in ("scoop","ashore"):
            return False
        if action == "catch":
            return critters.request(self,target)
        if target is None and action in ("feed","light"):
            obj = 35 if action=="feed" else 46
            target = next((p for p in (self.position,*self.neighbors(*self.position))
                           if self.tile(*p).seen and self.tile(*p).obj==obj),None)
        cooking = action=="craft" and product in forage.COOKING
        if cooking:
            target = encounters.fire_target(self,target)
            if not target:
                self.notify("需要先点燃一堆篝火。")
                return False
        target = target or self.position
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return False
        t = self.tile(*target)
        if action=="watch":
            why = rescue.can_watch(self,target)
            if why:
                self.notify(why)
                return False
        if action in encounters.EXTRA or action=="search" and t.obj in (36,37):
            reason = encounters.problem(self,target,"salvage" if action=="search" else action)
            if reason:
                self.notify(reason)
                return False
        if action=="swim":
            return waters.enter(self,target)
        if action=='search' and t.obj not in (36,37) and ecology.wait(self,target):
            self.notify("这里搜空了，" + ecology.wait_label(self,target) + "再看看。")
            return False
        if action in ('open','beacon','watch','search','fish','inspect','pick','sleep','warm','water','sow','repair','snuff') and any(
                pending and pending.name==action and pending.target==target for pending in (self.job,self.queued)):
            return True
        if self.job and self.job.name=='chop' and self.job.target==target and action in ('chop','gather'):
            return True
        if action == "build" and t.unfinished:
            if product not in (-1, t.obj):
                self.notify("这里正在建造" + BUILDINGS[t.obj] + "，请选择继续建造或另选空地。")
                return False
            product = t.obj
        if t.unfinished and action in ("light", "board", "eat", "fill"):
            self.notify("请先完成" + BUILDINGS[t.obj] + "的建造。")
            return False
        if self.boating and action not in ("search", "fish", "drink", "land", "rest", "bandage", "inspect", "seawater"):
            self.notify("先靠岸，再做这件事。")
            return False
        requirement = {"chop": "ROHAXT", "fish": "ROHANGEL", "hunt": "ROHSCHLEUDER",
                       "open": "ROHHAMMER", "light": "ROHSTREICHHOLZ", "dig": "ROHSCHAUFEL",
                       "uproot":"ROHSCHAUFEL","plant":"ROHSCHAUFEL"}.get(action)
        if requirement and not self.own(C[requirement]) and not (action == "light" and self.fire_tool()):
            self.notify("需要先制作" + NAMES[C[requirement]] + "。")
            return False
        duration = timing.DURATIONS.get(action, 2.)
        problem = ""
        if action in encounters.EXTRA:
            duration = encounters.EXTRA[action]
        if action=="feed":
            mix = mix if mix is not None else fuel.default(self,product)
            if not mix or any(i not in fuel.TYPES or type(n)!=int or n<=0 for i,n in mix.items()) or self.shortage(mix):
                self.notify("背包里没有足够的燃料。")
                return False
        if t.art == LAKE and action in ("search", "dig"):
            self.notify("这里是湖水。可在湖边饮水、装水或钓鱼。")
            return False
        if action in ("uproot","plant"):
            problem = garden.problem(self,target,action=="uproot")
            duration = 3.45 if action=="uproot" else 3.
        elif action == "beacon":
            product = -1
            problem = beacon.problem(self,target)
        elif action == "gather":
            for pending in (self.job,self.queued):
                if pending and pending.name=="gather" and pending.target==target and not pending.hit:
                    return True
            product = self.find_at(target)
            if not product:
                self.notify("这里没有可以拾取的东西。")
                return False
            duration = timing.LOG_SECONDS if product==forage.WOODPILE else 1.5 if product in forage.STORY else 1.05
        elif action == "use":
            problem = forage.use_problem(self,product)
            duration = 1.8 if product == forage.BALM else 1.55
        elif action == "craft":
            if product not in RECIPES:
                return False
            duration = craft_seconds(product)
            costs, prerequisite = self.ingredients(product),RECIPES[product][1]
            if prerequisite and not self.own(prerequisite):
                problem = "先制作" + NAMES[prerequisite]
            elif self.craft_full(product):
                problem = "绷带已满。" if product == 181 else "已经拥有这件工具。"
            else:
                problem = forage.blocked(self,product,target if cooking else None) or self.shortage(costs)
        elif action == "eat" and t.obj not in (29, 38):
            problem = "请选中成熟浆果或作物。"
        elif action == 'eat' and (t.fallow or botany.stage(self,target)==4):
            problem = '这里需要播种。' if t.fallow else '已经枯萎了，可以收集枯枝。'
        elif action == 'eat' and (t.crop>0 or t.unfinished or botany.stage(self,target)<2):
            problem = '还没长熟，过会儿再来。'
        elif action in ("drink", "fill") and product != 180 and not self.freshwater(t):
            problem = "请选中淡水。"
        elif action == "drink" and product == 180 and self.stored_water <= 0:
            problem = "水壶空了，先去装水。"
        elif action == "fill" and not self.waterskin:
            problem = "需要先制作水壶。"
        elif action == "bandage" and self.bandages <= 0:
            problem = "没有绷带。"
        elif action == "chop" and t.obj not in TIMBER and not (t.obj==34 and self.own(C["ROHSCHAUFEL"])):
            problem = "请选中一棵普通树木。"
        elif action == "open" and t.cache < 0:
            problem = "这里没有漂流补给箱。"
        elif action == "light" and t.obj != 46:
            problem = "请先建造篝火堆。"
        elif action == "feed" and t.obj != 35:
            problem = "火已熄灭，请重新点燃。"
        elif action == "build":
            problem = self.prepare_build(target, product)
        elif action == 'fish' and t.art==1 and not self.boating and not any(self.walkable(*p,explored=False) for p in self.neighbors(*target)):
            problem = "请选中靠岸的海面，或乘独木舟出海。"
        elif action == "fish" and not any(self.tile(*p).art in (1, LAKE) or 1 <= self.tile(*p).obj <= 24 for p in [target, *self.neighbors(*target)]):
            problem = "需要走到水边钓鱼。"
        elif action == "hunt" and t.obj not in TREES:
            problem = "请选择附近的树木。"
        elif action == "board" and (self.boating or t.obj != 40 or t.unfinished):
            problem = "请选中造好的独木舟。"
        elif action == "board" and self.launch_cell(target) is None:
            problem = "船边的水面被挡住了，换一处空旷的海岸。"
        elif action == "land" and (not self.boating or t.art in (1, 3, LAKE) or t.obj != -1 or t.cache >= 0 or target==self.lamp_site):
            problem = "请选择空旷岸边。"
        elif action == "destroy" and (t.obj not in BUILDINGS and t.obj != 35 or t.art == 1):
            problem = "请选择要拆除的建筑。"
        if problem:
            self.notify(problem)
            return False
        local = action in ("craft", "bandage", "rest","use") or action == "drink" and product == 180
        if cooking or action=="rest" and t.obj in (39,45):
            local = False
        adjacent = (action in ("open", "land") or action=="seawater" and not self.boating or t.obj in FIREPITS
                    or action == "build" and product == 46
                    or action in ("drink", "fill") and target != self.position
                    or action == "board" and t.art == 1 or t.obj in (36, 37)
                    or action == "fish" and not self.boating and t.art in (1, LAKE)
                    or action == "search" and t.cache >= 0)
        if action=='hunt' or action == 'build' and product in (43, 44, 45):
            # Working from an adjacent square still works, including on a
            # legacy coast. Never send someone already under a tree away.
            local = target == self.position or target in self.neighbors(*self.position)
        route = [] if local else self.path(target, adjacent=adjacent)
        if route is None:
            self.notify("走不到目标旁边，试试另一侧。")
            return False
        self.cancel()
        task = Job(action, target, duration, product)
        steps = timing.sea_steps(self,task)
        if steps:
            task.duration = timing.SEA_SWEEP*len(steps)
        if action=="feed":
            task.mix = dict(mix)
        if action in rhythm.WINDOWS:
            task.level = rhythm.difficulty(self,task)
        if action=="fish":
            task.variant = self.search_count%4
            fishing.setup(self,task)
            self.search_count += 1
        if action=='chop':
            task.variant = botany.stage(self,target)
            task.product = t.obj
        if action=='search' or action=='pick' and t.obj in TREES:
            if t.obj in TREES:
                task.duration = 4.2
            task.variant = (self.seed + self.search_count + target[0]*7 + target[1]) % 4
            if action=="search" and t.obj in TREES:
                from . import shake
                shake.setup(self,task)
            self.search_count += 1
        self._begin_task(task,route)
        return self.job is task or self.queued is task

    def _begin_task(self, task, route):
        if task.name in ("gather","beacon"):
            task.aim = self.pickup_aim(task.target,task.product,route)
        if route:
            self.route, self.queued = route, task
        else:
            self._arrive(task)

    def launch_cell(self, target):
        # A moored canoe already occupies its launch cell.
        if self.tile(*target).art == 1:
            return target
        return next((p for p in self.neighbors(*target)
                     if self.tile(*p).art == 1 and self.tile(*p).obj == 0), None)

    def prepare_build(self, target, product):
        t = self.tile(*target)
        if target==self.lamp_site:
            return "这里立着岸灯，请换一处空地。"
        if t.unfinished:
            return ""
        if product not in BUILDINGS:
            return "请先选择要建造的工程。"
        if self.find_at(target)==forage.WOODPILE:
            return "这里有砍下的木料，先按 E 拾取。"
        if self.find_at(target) in (*forage.STORY,forage.MARK):
            return "这里有遗物或路标，先按 E 收好它。"
        prerequisite = {38: "ROHEGGE", 40: "ROHAXT", 41: "ROHAXT",
                        43: "ROHHAMMER", 44: "ROHHAMMER", 45: "ROHHAMMER"}.get(product)
        if prerequisite and not self.own(C[prerequisite]):
            return "需要" + NAMES[C[prerequisite]]
        if product == 43 and t.obj != 34 or product == 44 and t.obj != 43 or product == 45 and t.obj != 44:
            return "树屋需要按大树、梯子、平台、树屋的顺序施工。"
        if product not in (43, 44, 45) and (t.art in (1, LAKE) or t.obj != -1 or t.cache >= 0):
            return "请选择空旷陆地建造。"
        if t.kind != 0:
            return "请选择平坦地面建造。"
        if product == 38 and t.art != 4:
            return "农田需要湿润土壤。可在河边开垦，或用水管引水。"
        if product == 40 and self.launch_cell(target) is None:
            return "请选择紧邻空旷水面的海岸建造独木舟。"
        return ""

    @staticmethod
    def freshwater(tile):
        return tile.art == LAKE or 1 <= tile.obj <= 24 or tile.obj == 41 and tile.phase == 1 and not tile.unfinished

    def irrigate(self):
        from .irrigation import irrigate
        irrigate(self)

    def _start_build(self, job):
        t = self.tile(*job.target)
        if not t.unfinished:
            self.flowers.discard(job.target)
            self.roots.pop(job.target,None)
            self.patches.pop(job.target,None)
            self.finds.pop(job.target,None)
            self.regrow.pop(job.target,None)
            self.plants.pop(job.target,None)
            t.obj, t.work = job.product, BUILD_WORK
            t.offset = None
            t.remaining = {i: n for i, n in enumerate(DATA["sprites"][t.obj][9]) if n > 0}
            t.phase = DATA["sprites"][t.obj][5]
            self.changed += 1
        if t.obj not in self.journal.worked:
            self.journal.worked.append(t.obj)
        for item, required in list(t.remaining.items()):
            used = min(required, self.inventory.get(item, 0))
            self.inventory[item] = self.inventory.get(item, 0) - used
            t.remaining[item] -= used
            if t.remaining[item] == 0:
                del t.remaining[item]
        if t.remaining:
            self.notify("施工暂停，还需" + self.shortage(t.remaining))
            self.job = None
        else:
            t.work = max(0, t.work - timing.STAGE_WORK)
            if t.work <= 0:
                t.phase = 0
                if t.obj == 38:
                    t.crop = 120
                    botany.start(self,job.target,0.)
                self.journal.finished.append(t.obj)
                self.notify(BUILDINGS[t.obj] + "建好了。")
                self.job = None
                self.changed += 1
                if t.obj == 41:
                    self.irrigate()
            else:
                job.elapsed = 0

    def _advance_chop(self,job):
        # Cutting and picking up are distinct saveable events. An interruption
        # between them leaves a real, clickable stack, never a standing tree.
        t = self.tile(*job.target)
        when = timing.chop_time(job)
        if when >= timing.BREAK and t.obj in TREES:
            job.product = t.obj
            self.piles[job.target] = rhythm.logs(self,job)
            ecology.cut(self,job.target,t.obj)
            t.obj, t.offset = -1, None
            self.regrow.pop(job.target,None)
            self.finds[job.target] = forage.WOODPILE
            self.changed += 1
        if when >= timing.LOGS_READY and self.find_at(job.target)==forage.WOODPILE:
            # Continue the same command even at dusk. Old saves may still
            # have the traveller in a neighbouring tile when the tree falls.
            route = self.path(job.target)
            self.job = None
            if route is not None:
                self._begin_task(Job("gather",job.target,timing.LOG_SECONDS,forage.WOODPILE),route)

    def complete(self):
        job, self.job = self.job, None
        t = self.tile(*job.target)
        action = job.name
        if action == "build":
            self.job = job
            self._start_build(job)
            return
        if action=="watch":
            rescue.watch(self,job)
        elif action in encounters.EXTRA:
            encounters.finish(self,job)
        elif action in ("uproot","plant"):
            garden.finish(self,job)
        elif action in ("swim","ashore"):
            waters.finish(self,job)
        elif action == "catch":
            critters.finish(self,job)
        elif action == "beacon":
            beacon.finish(self,job)
        elif action == "gather":
            return  # The hand already took it at PICKUP_CONTACT.
        elif action == "use":
            forage.use(self,job.product)
        elif action == "craft":
            costs = self.ingredients(job.product)
            reason = forage.blocked(self,job.product,job.target if job.product in forage.COOKING else None) or self.shortage(costs)
            if job.product in forage.COOKING and job.target not in self.neighbors(*self.position):
                reason = "离篝火太远，食材还在。"
            if reason or self.craft_full(job.product):
                self.notify(reason or "已有这件物品。")
                return
            for item, count in costs.items():
                self.inventory[item] -= count
            if job.product == 180:
                self.waterskin = True
            elif job.product == 181:
                self.bandages += 1
            else:
                self.inventory[job.product] = self.inventory.get(job.product,0)+(2 if forage.SILVER in costs else 1)
            if job.product == forage.CHIME:
                self.journal.mark(f"story{forage.CHIME}")
                self.audio_events.append("归岸风铃")
            if job.product == forage.LANTERN:
                self.journal.mark("lantern")
            self.journal.made.append(job.product)
            if forage.SILVER in costs:
                self.notify('一尾银鳞鱼，烤鱼 ×2。')
            elif job.product == forage.CHIME:
                self.notify("归岸风铃响了三声。求救信号积累速度提高 25%。")
            elif job.product == forage.LANTERN:
                self.notify("月露灯系在了背包上，入夜会自己亮起来。")
            else:
                self.notify("制作完成，" + NAMES[job.product] + "。")
        elif action == "search":
            if t.obj in (36, 37):
                if not (self.boating or self.swimming==1) or job.target not in self.neighbors(*self.position):
                    self.notify("需要靠近沉船打捞。")
                    return
                item = C["ROHFERNROHR"] if t.obj == 36 else C["ROHKARTE"]
                if self.own(item):
                    self.notify("这艘沉船已经搜过了。")
                    return
                self.gain(item, 1)
                self.reveal(2 if self.own(C['ROHFERNROHR']) else 1)
                self.notify("打捞得到" + NAMES[item] + "。")
                self.journal.mark("search")
            else:
                ecology.harvest(self,job)
        elif action == "chop":
            self._advance_chop(job)
        elif action == "eat":
            food = self.food
            self.food = min(100, food + (35 if t.obj == 38 else 20))
            t.crop = 90 if t.obj == 29 else 120
            if t.obj==38:
                botany.start(self,job.target,0.)
            self.journal.mark("food")
            gain = round(self.food-food)
            self.notify(("吃了浆果，" if t.obj==29 else "吃了收获的作物，")+
                        (f"饱食 +{gain}。" if gain else "已经吃饱了。"))
        elif action == "drink":
            if job.product == 180:
                self.stored_water -= 1
            self.water = min(100, self.water + 25)
            self.journal.mark("water")
            self.notify("喝了淡水，水分 +25。")
        elif action == "fill":
            self.stored_water = 3
            self.journal.mark("fill")
            self.notify("水壶已装满，3 / 3。")
        elif action == "bandage":
            self.bandages -= 1
            self.health = min(100, self.health + 20)
            self.journal.mark("care")
        elif action in ("fish","scoop"):
            if action=="scoop":
                self.fish_gone[job.target] = ecology.now(self)+(120 if job.grade else waters.RETURN_DELAY)
            count = (1,2,3)[job.grade] if action=="fish" else (0,1,2)[job.grade]
            if job.duel and not job.grade:
                count = 0
            if count:
                silver = job.level>=2 and job.grade==2
                if silver:
                    self.gain(forage.SILVER,1)
                pearls = self.inventory.get(forage.PEARL,0)
                count += rhythm.bonus(self,job,forage.PEARL)
                self.gain(forage.FISH,count)
                self.journal.mark("fish" if action=="fish" else "handfish")
                size = ('小鱼','肥鱼','大鱼')[job.grade]
                self.notify(("钓到"+size if action=="fish" else "徒手捞鱼")+f" · 鲜鱼 ×{count}"
                            +("、银鳞鱼 ×1" if silver else "")
                            +("、海珠 ×1" if self.inventory.get(forage.PEARL,0)>pearls else ""))
            else:
                broken = job.duel.get("broken")
                if action=="fish" and fishtrack.active(job):
                    self.notify("鱼脱钩了。短按微调，尽量让白线留在金色区里。")
                elif action=="fish":
                    self.notify("拉得太紧，线断了。鱼猛冲时松开空格。" if broken else "鱼脱钩了。趁它停下来，按住空格收线。")
                else:
                    self.notify("鱼钻进深水了，约 4 秒后会游回这里。")
                    self.notice_time = 3.8
        elif action=="hunt":
            self.food = min(100, self.food + 20)
            self.journal.mark(action)
            self.notify("获得一顿食物，饱食 +20。")
        elif action == "open":
            if t.cache < 0:
                return
            rewards = random.Random(self.seed + t.cache).sample(list(MATERIALS), 3)
            for item in rewards:
                self.gain(item, 2)
            extra = beacon.salvage(self,t.cache)
            t.cache = -1
            self.journal.mark("cache")
            self.notify("箱中收获 " + "、".join(NAMES[i] + " ×2" for i in rewards) + extra)
        elif action == "light":
            t.blend = {}
            t.obj, t.fuel, t.fire_id = 35, 800.0, self.next_fire
            t.offset = None
            self.next_fire += 1
            self.journal.mark("light")
        elif action == "feed":
            fuel.feed(self,t,job)
        elif action == "rest":
            self.health = min(100, self.health + 3)
        elif action == "board":
            sea = self.launch_cell(job.target)
            if sea:
                if t.art==1:
                    self.canoe_heading = int(t.phase)%360
                else:
                    self.aim_canoe(sea[0]-self.x,sea[1]-self.y)
                t.obj, t.phase, t.offset = (0 if t.art == 1 else -1), 0, None
                from .cinematics import begin_crossing
                begin_crossing(self, "board", (self.x, self.y), sea)
            else:
                self.notify("水面被挡住了，独木舟仍停在原处。")
        elif action == "land":
            sea = self.position
            # A moored canoe has no animated sprite cycle. Keep its bearing
            # in the tile's frame so leaving the seat cannot rotate the boat.
            self.tile(*sea).obj = 40
            self.tile(*sea).phase = self.canoe_heading
            self.tile(*sea).offset = None
            from .cinematics import begin_crossing
            begin_crossing(self, "land", (self.x, self.y), job.target)
        elif action == "destroy":
            if t.obj not in BUILDINGS and t.obj != 35:
                return
            was_pipe = t.obj == 41
            t.obj = 34 if 43 <= t.obj <= 45 else -1
            t.work, t.remaining, t.offset = 0, {}, None
            t.fuel, t.phase, t.crop, t.fire_id = 0, 0, 0, 0
            t.blend,t.wear,t.fallow = {},0,False
            self.plants.pop(job.target,None)
            if t.obj==34:
                botany.start(self,job.target,.45)
            if was_pipe:
                self.irrigate()
            self.notify("拆除完成。")
        elif action == "dig":
            if not self.own(C["ROHKARTE"]):
                self.notify("需要先找到藏宝图。")
            elif list(job.target) != self.treasure:
                self.notify("这里没挖到宝藏。")
            else:
                self.gain(144, 5)
                self.gain(145, 5)
                self.treasure = [-1, -1]
                self.notify("挖到宝藏，原木 ×5，石头 ×5。")
        self.changed += 1

    def update(self, dt):
        dt = min(.1, max(0, dt))
        self.notice_time = max(0, self.notice_time - dt)
        self.spark = max(0,self.spark-dt)
        self.state_time += dt
        if self.state == "intro":
            if self.state_time - dt < 3 <= self.state_time:
                self.audio_events.append("crash.wav")
            if self.state_time - dt < 5 <= self.state_time:
                self.audio_events.append("platsch.wav")
            from .cinematics import reveal_intro
            reveal_intro(self)
            if self.state_time >= 8:
                self.finish_intro()
            return
        if self.state == "dying":
            if self.state_time >= 2.4:
                self.state = "dead"
            return
        if self.state == "crossing":
            from .cinematics import advance_crossing
            advance_crossing(self, dt)
            return
        if self.state.startswith("rescue"):
            from .cinematics import advance_rescue
            advance_rescue(self, dt)
            return
        if self.state in ("sleep_enter", "sleep_exit"):
            duration = 3.2 if self.tile(*self.position).obj == 45 else 1.5
            if self.state_time >= duration:
                self.state = "night" if self.state == "sleep_enter" else "play"
                self.state_time = 0
            return
        if self.state == "night":
            if self.state_time >= 36:
                self.morning()
            return
        if self.state != "play":
            return
        self.minute = min(seasons.BEDTIME, self.minute + dt * 2.5)
        ecology.advance(self,dt)
        waters.advance(self,dt)
        if self.torch and seasons.bloom(self) and not self.own(forage.LANTERN):
            self.torch = max(0.,self.torch-dt*(1+.35*self.weather))
            if not self.torch:
                self.notify("火把烧尽了。回营地或再扎一支吧。")
        # Stretch the old food and water budget across the longer walking day.
        self.food = max(0, self.food - dt * .06)
        self.water = max(0, self.water - dt * .08)
        season,weather = self.season,self.weather
        if weather and season!=seasons.WINTER:
            self.water = min(100, self.water + dt * .04)
        elif 240 <= self.minute < 480:
            self.water = max(0, self.water - dt * .03125)
        self.health = min(100, max(0, self.health + dt * (self.water + self.food - 100) * .0025))
        if self.health <= 25 and not self.low_warning:
            self.low_warning = True
            self.state = "critical"
            self.notify("身体快撑不住了，先补水、进食或包扎，再继续行动。")
            if self.health > 0:
                return
        if self.health > 45:
            self.low_warning = False
            self.last_chance = False
        if self.health <= 0:
            self.state, self.state_time = "dying", 0
            self.returning = False
            self.route.clear()
            self.job = self.queued = None
            return
        if seasons.REMINDER<=self.minute<seasons.BEDTIME and not self.dusk_notice and self.notice_time<=0:
            self.notify("21 点就要休息了，今晚在哪儿歇脚呢？")
            self.dusk_notice = True
        berries = seasons.growth(season,weather,29)
        fields = seasons.growth(season,weather,38)
        fires,has_sos = [],False
        for x,column in enumerate(self.tiles):
            for y,t in enumerate(column):
                if t.crop > 0 and (t.obj != 38 or t.art == 4):
                    t.crop = max(0, t.crop - dt * (fields if t.obj==38 else berries))
                if t.obj == 42 and not t.unfinished:
                    has_sos = True
                if t.obj == 35:
                    fuel.burn(self,t,dt)
                    if t.obj==35:
                        fires.append((x,y))
        self._advance_route(dt)
        critters.advance(self,dt)
        if self.approaching_pickup():
            # Manual movement can leave us anywhere in this cell. No gesture
            # time accrues until the last real footstep has landed.
            if (self.position != self.job.target or
                    self.job.name=="gather" and self.find_at(self.job.target) != self.job.product):
                self.cancel()
            else:
                self._walk_step(self.job.aim,dt)
        elif self.job:
            if ((self.job.name=='craft' and self.job.product in forage.COOKING
                 or self.job.name in ('warm','snuff','feed')) and self.tile(*self.job.target).obj!=35):
                self.cancel()
                self.notify("火熄了，背包里的东西还在。")
                return
            self.job.elapsed += dt
            if self.job.duel:
                fishing.tick(self,self.job,dt)
            if (self.job.name=="gather" and not self.job.hit
                    and self.job.elapsed >= timing.PICKUP_CONTACT*self.job.duration):
                if not forage.collect(self,self.job):
                    self.cancel()
                    return
                self.job.hit = True
                self.changed += 1
            if self.job.name=="chop" and self.job.elapsed < self.job.duration:
                self._advance_chop(self.job)
            if self.job and self.job.elapsed >= self.job.duration:
                self.complete()
        elif not self.route and self.queued:
            task,self.queued = self.queued,None
            self._arrive(task)
        if self.state != "play":
            return
        if self.minute >= seasons.BEDTIME and not self.swimming and not (self.job or self.route or self.queued):
            if not self.dusk_spoken:
                self.dusk_spoken = True
                self.notify(self.rng.choice(("收工了，明天再接着干。", "忙了一天，该睡一觉了。", "今天就到这里吧。", "听，海浪在催我休息。")))
            self.dusk_wait += dt
            if self.dusk_wait >= 1.8:
                self._nightfall()
        rescue.advance(self,dt,has_sos,fires)
        if (self.signal >= 360000 and self.state == "play" and not (self.boating or self.swimming)
                and not (self.job or self.route or self.queued)
                and getattr(self, "_rescue_attempt", None) != self.changed):
            from .cinematics import start_rescue
            self._rescue_attempt = self.changed
            start_rescue(self)

    def route_aim(self):
        """Get back onto a clear centre line after off-centre manual movement."""
        target = self.route[0]
        if len(self.route)==1 and self.queued and self.queued.name in ("gather","beacon"):
            # Do not walk over a find to reach the centre then double back.
            # A tree at our back may require the original clear centre line.
            if not self.trunk_in_way(*self.queued.aim):
                return self.queued.aim
        if self.swimming or self.boating or not self.trunk_in_way(*target):
            return target
        x, y = self.position
        if not self.trunk_in_way(x, y):
            return x, y
        # The trunk is strictly inside one quadrant. From outside it, at
        # least one axis leads to a clear centre line without cutting through.
        if not self.trunk_in_way(x, self.y):
            return x, self.y
        return self.x, y

    def _advance_route(self, dt):
        if not self.route:
            return
        tx, ty = self.route[0]
        start = self.position
        if abs(tx - start[0]) + abs(ty - start[1]) > 1 or not self.walkable(tx, ty, explored=False):
            self.cancel()
            return
        aim = self.route_aim()
        arrived = self._walk_step(aim,dt)
        if arrived and (aim == self.route[0] or
                        (len(self.route)==1 and self.queued and self.queued.name in ("gather","beacon")
                         and aim==self.queued.aim)):
            self.route.pop(0)
        if arrived or self.position != start:
            self.reveal(2 if self.own(C["ROHFERNROHR"]) else 1)

    def _walk_step(self, aim, dt):
        tx, ty = aim
        px, py = project(self.x, self.y)
        qx, qy = project(tx, ty)
        length = math.hypot(qx - px, qy - py)
        quiet = self.sneaking
        if self.boating and dt>0:
            self.aim_canoe(tx-self.x,ty-self.y)
        step = dt * (30 if self.swimming else 48 if self.boating else 19 if quiet else 42)
        if length <= step:
            self.x, self.y = tx, ty
            return True
        self.x += (tx - self.x) * step / length
        self.y += (ty - self.y) * step / length
        return False

    def _nightfall(self):
        if self.boating:
            self.state, self.state_time = "night", 0
            return
        shelters = []
        for x in range(max(0, round(self.x) - 6), min(60, round(self.x) + 7)):
            for y in range(max(0, round(self.y) - 6), min(60, round(self.y) + 7)):
                t = self.tile(x, y)
                if t.obj in (39, 45) and not t.unfinished:
                    path = self.path((x, y))
                    if path is not None:
                        shelters.append(path)
        if shelters:
            route = min(shelters, key=len)
            if route:
                self.route = route
                return
        sheltered = self.shelter() in (39, 45)
        self.state, self.state_time = ("sleep_enter" if sheltered else "night"), 0

    def shelter(self):
        tile = self.tile(*self.position)
        return tile.obj if not self.boating and not tile.unfinished and tile.obj in (39, 45) else None

    def morning(self):
        if self.state != "night":
            return
        shelter = self.shelter()
        if shelter and self.tile(*self.position).wear>=3:
            self.health = max(0,self.health-5)
        if not self.night_health_applied:
            outdoors = -8 if self.own(forage.MAT) and not self.boating else -20
            self.health = min(100, self.health + (20 if shelter == 45 else -5 if shelter == 39 else outdoors))
        self.night_health_applied = False
        self.day += 1
        for column in self.tiles:
            for tile in column:
                if tile.obj in (39,45) and not tile.unfinished:
                    tile.wear = min(3,tile.wear+1)
        self.stamina = 100.
        waters.waterline(self)
        self.changed += 1
        self.minute = 0
        self.journal = Journal()
        self.dusk_spoken, self.dusk_wait = False, 0
        self.dusk_notice = False
        if (self.day-1)%seasons.DAYS==0:
            current = seasons.YEAR[self.season]
            self.notify(f"{current.name}天到了。"+current.detail)
        self.state, self.state_time = ("sleep_exit" if shelter in (39, 45) else "play"), 0
        if self.health <= 0:
            if not self.last_chance:
                self.health, self.last_chance, self.low_warning = 1, True, True
                self.state = "critical"
                self.notify("这一夜几乎耗尽了力气。先补充食物和淡水，必要时包扎。")
            else:
                self.health = 0
                self.state = "dying"

    def save(self, path):
        payload = {key: getattr(self, key) for key in (
            "seed", "x", "y", "inventory", "water", "food", "health", "day", "minute",
            "stored_water", "bandages", "waterskin", "boating", "signal", "state", "state_time",
            "next_fire", "treasure", "intro_wreck", "river", "low_warning")}
        payload["rescue"] = self.rescue
        payload.update(surveyed=self.surveyed,sighting=self.sighting,observations=self.observations,bay=self.bay,smoke=self.smoke,smoke_source=self.smoke_source)
        payload["finds"] = [[x,y,i,self.regrow.get((x,y),0)] for (x,y),i in self.finds.items()]
        payload["sparse_finds"] = True
        payload["bank_soil"] = True
        payload["rechart"] = self.rechart
        payload["canoe_heading"] = self.canoe_heading
        payload["search_count"] = self.search_count
        payload.update(ecology.save(self))
        payload.update(botany.save(self))
        payload.update(waters.save(self))
        payload.update(garden.save(self))
        payload['torch'] = self.torch
        payload["animals"] = [[x,y,asdict(a)] for (x,y),a in self.animals.items()]
        payload["catches"] = self.catches
        payload["memories"] = self.memories
        payload["start_season"] = self.start_season
        payload["lamp_parts"], payload["lamp_site"] = self.lamp_parts, self.lamp_site
        payload["notice"], payload["notice_time"] = self.notice, self.notice_time
        payload["cinematic"] = self.cinematic
        payload["dusk_spoken"], payload["dusk_wait"] = self.dusk_spoken, self.dusk_wait
        payload["dusk_notice"] = self.dusk_notice
        payload["last_chance"], payload["night_health_applied"] = self.last_chance, self.night_health_applied
        payload.update(format="stillshore-python", version=1,
                       tiles=[[vars(t) for t in column] for column in self.tiles],
                       journal=asdict(self.journal), job=asdict(self.job) if self.job else None,
                       queued=asdict(self.queued) if self.queued else None, route=self.route,
                       rng=self.rng.getstate())
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temporary.replace(path)

    @classmethod
    def load(cls, path):
        try:
            return cls._decode(json.loads(Path(path).read_text(encoding="utf-8-sig")))
        except (json.JSONDecodeError, UnicodeError) as error:
            raise ValueError("旅程文件已损坏，请从「恢复备份」选择其他进度。") from error
        except (TypeError, IndexError, KeyError, AttributeError, OverflowError, RecursionError) as error:
            raise ValueError("旅程数据不完整，请从「恢复备份」选择另一份进度。") from error

    @classmethod
    def _decode(cls, data):
        if data.get("format") != "stillshore-python" or data.get("version") != 1:
            raise ValueError("存档版本无法识别")
        if len(data["tiles"]) != 60 or any(len(c) != 60 for c in data["tiles"]):
            raise ValueError("地图尺寸错误")
        if not isinstance(data["seed"], int):
            raise ValueError("存档中的岛屿编号无效")
        game = cls(data["seed"], generate=False)
        game.start_season = data.get("start_season",seasons.SPRING)
        if type(game.start_season) is not int or game.start_season not in range(len(seasons.YEAR)):
            raise ValueError("存档中的季节无效")
        scalar_fields = {"seed", "x", "y", "water", "food", "health", "day", "minute", "stored_water",
                         "bandages", "waterskin", "boating", "signal", "state", "state_time", "next_fire",
                         "treasure", "intro_wreck", "river", "low_warning", "rescue", "cinematic", "dusk_spoken", "dusk_wait", "dusk_notice", "last_chance", "night_health_applied", "notice", "notice_time"}
        for key, value in data.items():
            if key in scalar_fields:
                setattr(game, key, value)
        # Early format-1 saves only stored the wreck and stream on tiles.
        # Never generate a replacement island to recover those coordinates.
        if "intro_wreck" not in data:
            wreck = next(([x, y] for x, column in enumerate(data["tiles"])
                          for y, tile in enumerate(column) if tile.get("obj") == 36), None)
            if wreck is None and game.state == "intro":
                raise ValueError("开场存档缺少沉船位置。")
            game.intro_wreck = wreck or list(game.position)
        if "river" not in data:
            game.river = [[x, y] for x, column in enumerate(data["tiles"])
                          for y, tile in enumerate(column) if 1 <= tile.get("obj", -1) <= 24]
        if not all(math.isfinite(v) for v in (game.x, game.y, game.water, game.food, game.health, game.minute)):
            raise ValueError("存档中存在无效数值")
        # Old keyboard movement allowed a fraction of a tile past the outer
        # cell center even though that position could not be loaded again.
        if not (-.5 < game.x < 59.5 and -.5 < game.y < 59.5 and isinstance(game.day, int) and game.day >= 1):
            raise ValueError("存档中的人物位置无效")
        game.x, game.y = max(0, game.x), max(0, game.y)
        if "start_season" not in data and game.state in ("play","critical"):
            game.dusk_wait,game.dusk_spoken,game.dusk_notice = 0.,False,False
        if not (isinstance(game.next_fire, int) and game.next_fire >= 1 and 0 <= game.dusk_wait < 1e9
                and 0 <= game.stored_water <= 3 and 0 <= game.bandages <= 3 and 0 <= game.signal <= 360000
                and 0 <= game.minute <= seasons.BEDTIME and isinstance(game.notice, str) and 0 <= game.notice_time <= 60):
            raise ValueError("存档中的补给或时间无效")
        def point(values, *, grid=False):
            return (len(values) == 2 and all(math.isfinite(v) and abs(v) < 10000 for v in values)
                    and (not grid or all(0 <= v < 59.5 for v in values)))
        if (not point(game.treasure) or not point(game.intro_wreck, grid=True)
                or not all(isinstance(i, int) for i in game.intro_wreck)):
            raise ValueError("存档中的岛屿坐标无效")
        if not (0 <= game.water <= 100 and 0 <= game.food <= 100 and 0 <= game.health <= 100 and 0 <= game.minute <= seasons.BEDTIME):
            raise ValueError("存档中的资源或时间无效")
        states = {"intro", "play", "critical", "dying", "dead", "night", "sleep_enter", "sleep_exit", "crossing",
                  "rescue_walk", "rescue_approach", "rescue_board", "rescue_depart", "credits"}
        if game.state not in states or not math.isfinite(game.state_time) or game.state_time < 0:
            raise ValueError("存档中的动作状态无效")
        game.inventory = {int(k): int(v) for k, v in data["inventory"].items()}
        game.search_count = max(0,int(data.get("search_count",0)))
        game.tiles = [[Tile(**t) for t in column] for column in data["tiles"]]
        for column in game.tiles:
            for t in column:
                if not (all(isinstance(i, int) for i in (t.kind, t.art, t.obj, t.height, t.fire_id, t.cache))
                        and 0 <= t.kind <= 12 and 0 <= t.art <= LAKE and -1 <= t.obj < 180 and 0 <= t.height <= 20):
                    raise ValueError("存档中的地块数据无效")
                if t.art == LAKE and (t.kind or t.obj != -1 or t.cache >= 0):
                    raise ValueError("存档中的湖泊数据无效")
                if t.offset is not None and not point(t.offset):
                    raise ValueError("存档中的物件位置无效")
                if not all(math.isfinite(v) for v in (t.phase, t.work, t.fuel, t.crop)):
                    raise ValueError("存档中的建筑数值无效")
                t.blend = fuel.check(t.blend,True)
                if t.blend and not math.isclose(t.fuel,sum(t.blend.values())) or t.wear not in range(4) or type(t.fallow)!=bool:
                    raise ValueError('营地记录无效')
                t.remaining = {int(k): int(v) for k, v in t.remaining.items()}
                if any(i not in MATERIALS or n <= 0 or n > 1000 for i, n in t.remaining.items()):
                    raise ValueError("存档中的施工材料无效")
        from .terrain import restore_flow
        restore_flow(game)
        if not data.get("bank_soil"):
            game.irrigate()
        forage.restore(game,data)
        ecology.restore(game,data)
        game.torch = data.get('torch',0.)
        if not 0<=game.torch<=120:
            raise ValueError('火把记录无效')
        beacon.restore(game,data)
        critters.restore(game,data)
        game.journal = Journal(**data["journal"])
        game.journal.loot = {int(k): int(v) for k, v in game.journal.loot.items()}
        if (not all(isinstance(rows, list) for rows in (game.journal.events, game.journal.made,
                                                        game.journal.worked, game.journal.finished))
                or type(game.journal.gathered) is not int or game.journal.gathered<0
                or any(not isinstance(e, str) for e in game.journal.events)
                or any(i not in NAMES for i in game.journal.made)
                or any(i not in BUILDINGS for i in game.journal.worked + game.journal.finished)):
            raise ValueError("存档中的手记数据无效")
        for key in ("job", "queued"):
            if data[key]:
                data[key]["target"] = tuple(data[key]["target"])
                saved_job = data[key]
                if not isinstance(saved_job["name"], str) or not isinstance(saved_job.get("product", -1), int):
                    raise ValueError("存档中的动作类型无效")
                if len(saved_job["target"]) != 2 or not all(isinstance(n, int) and 0 <= n < 60 for n in saved_job["target"]):
                    raise ValueError("存档中的动作目标无效")
                if not (0 < saved_job["duration"] <= 120 and 0 <= saved_job["elapsed"] <= saved_job["duration"]):
                    raise ValueError("存档中的动作进度无效")
                if saved_job["name"] == "craft" and saved_job["product"] not in RECIPES:
                    raise ValueError("存档中的配方无效")
                if saved_job["name"] == "use" and saved_job["product"] not in forage.USABLE:
                    raise ValueError("存档中的使用物品无效")
                if saved_job["name"] == "catch" and saved_job["target"] not in game.animals:
                    raise ValueError("存档中的捕捉目标无效")
                if saved_job.get("aim") is not None:
                    if not point(saved_job["aim"],grid=True):
                        raise ValueError("存档中的动作位置无效")
                    saved_job["aim"] = tuple(saved_job["aim"])
                if (saved_job.get("hit") is not None and type(saved_job["hit"]) is not bool
                        or saved_job.get("variant",0) not in range(5 if saved_job['name']=='chop' else 4)
                        or not -1<=saved_job.get("stop",-1)<=1
                        or type(saved_job.get("attempted",False))!=bool
                        or type(saved_job.get("grade",0))!=int or saved_job.get("grade",0) not in range(3)):
                    raise ValueError("存档中的动作细节无效")
                if saved_job["name"] == "build" and saved_job["product"] not in BUILDINGS:
                    tile = game.tile(*saved_job["target"])
                    if not tile.unfinished:
                        raise ValueError("存档中的建筑无效")
                    saved_job["product"] = tile.obj
                if saved_job.get("level",0) not in range(4):
                    raise ValueError("采集难度无效")
                saved_job["mix"] = fuel.check(saved_job.get("mix",{}))
                task = Job(**data[key])
                from . import shake
                shake.validate(task)
                fishing.validate(task)
                setattr(game,key,task)
        game.route = [tuple(p) for p in data["route"]]
        if len(game.route) > 3600 or any(len(p) != 2 or not all(isinstance(n, int) and 0 <= n < 60 for n in p) for p in game.route):
            raise ValueError("存档中的移动路线无效")
        if any(abs(x - u) + abs(y - v) > 1
               for (x, y), (u, v) in zip([game.position] + game.route, game.route)):
            raise ValueError("存档中的移动路线不连续")
        for job in (game.job,game.queued):
            if job and job.name=="beacon":
                if (game.boating or job.product!=-1 or beacon.problem(game,job.target)
                        or job.aim not in game.pickup_spots(job.target,-1)
                        or job is game.queued and (not game.route or game.route[-1]!=job.target or job.elapsed)
                        or job is game.job and (game.route or game.position!=job.target
                                               or job.elapsed and (game.x,game.y)!=job.aim)):
                    raise ValueError("存档中的岸灯施工进度无效")
            if not job or job.name!="gather":
                continue
            waiting = job is game.queued
            if (job.product not in forage.PICKABLE or game.boating
                    or waiting and (not game.route or game.route[-1]!=job.target)
                    or not waiting and (game.position!=job.target or game.route)):
                raise ValueError("存档中的采集目标无效")
            if job.aim is None and not job.hit:
                # Older journeys performed a generic search from anywhere
                # inside the tile. Restart the reach only after walking over.
                job.aim = game.pickup_aim(job.target,job.product,game.route)
                job.elapsed = 0.
            if (job.aim not in game.pickup_spots(job.target,job.product)
                    or job.elapsed and (waiting or (game.x,game.y)!=job.aim)
                    or bool(job.hit) != (job.elapsed>=timing.PICKUP_CONTACT*job.duration)
                    or game.find_at(job.target) != (None if job.hit else job.product)):
                raise ValueError("存档中的采集进度无效")
        waters.restore(game,data)
        garden.restore(game,data)
        botany.restore(game,data)
        game.canoe_heading = data.get("canoe_heading",0)
        if type(game.canoe_heading)!=int or not 0<=game.canoe_heading<360:
            raise ValueError("独木舟朝向错误")
        rescue.restore(game,data)
        if game.state.startswith("rescue") and not game.rescue or game.state == "crossing" and not game.cinematic:
            raise ValueError("存档缺少演出进度")
        if game.state == "crossing":
            scene = game.cinematic
            if not (scene["kind"] in ("board", "land") and 0 < scene["duration"] <= 10
                    and 0 <= scene["elapsed"] <= scene["duration"]
                    and all(point(scene[k], grid=True) for k in ("start", "end"))):
                raise ValueError("存档中的上下船进度无效")
        if game.state.startswith("rescue") and not 0<=game.rescue.get("turn",1.)<=1:
            raise ValueError("救援船转向进度错误")
        if game.state.startswith("rescue") and not all(point(game.rescue[k]) for k in ("ship", "dock", "outer")):
            raise ValueError("存档中的救援位置无效")
        game.clear_old_firepit()
        if game.state == "rescue_walk" and any(not game.walkable(*p, explored=False) for p in game.route):
            raise ValueError("存档中的接船路线被阻挡")
        if game.state == "critical" and not game.notice:
            game.notify("身体快撑不住了，先补水、进食或包扎。")
        rng = data["rng"]
        game.rng.setstate((rng[0], tuple(rng[1]), rng[2]))
        if game.state == "intro":
            from .cinematics import reveal_intro
            reveal_intro(game, history=True)
        return game
