"""Simulation, commands and saves. This module has no display dependencies."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
import json
import heapq
import math
from pathlib import Path
import random

DATA = json.loads(Path(__file__).with_name("data.json").read_text(encoding="utf-8"))
C = DATA["constants"]
SIZE = 60
MATERIALS = {143: "树枝", 144: "原木", 145: "石头", 147: "棕叶", 149: "藤蔓"}
# Recipes follow the native version, including prerequisites.
TOOLS = ["ROHAXT", "ROHEGGE", "ROHANGEL", "ROHSCHLEUDER", "ROHHAMMER",
         "ROHSCHAUFEL", "ROHSTREICHHOLZ"]
NAMES = {C[key]: name for key, name in zip(TOOLS, DATA["voices"]["tools"][:7])}
NAMES.update(MATERIALS)
NAMES.update({180: "水壶", 181: "绷带", C["ROHFERNROHR"]: "望远镜", C["ROHKARTE"]: "藏宝图"})
BUILDINGS = dict(enumerate(DATA["voices"]["projects"], 38))
RECIPES = {
    C["ROHAXT"]: ({143: 1, 145: 1}, None),
    C["ROHEGGE"]: ({143: 1, 145: 1}, C["ROHAXT"]),
    C["ROHANGEL"]: ({143: 1, 149: 1}, None),
    C["ROHSCHLEUDER"]: ({145: 1, 149: 1}, None),
    C["ROHHAMMER"]: ({143: 2, 145: 2, 149: 1}, C["ROHAXT"]),
    C["ROHSCHAUFEL"]: ({144: 1, 143: 2, 149: 1}, C["ROHAXT"]),
    C["ROHSTREICHHOLZ"]: ({143: 2, 145: 2, 147: 1, 149: 1}, C["ROHAXT"]),
    180: ({147: 2, 149: 2}, None), 181: ({147: 3, 149: 1}, None),
}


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


@dataclass
class Journal:
    events: list[str] = field(default_factory=list)
    loot: dict[int, int] = field(default_factory=dict)
    made: list[int] = field(default_factory=list)
    worked: list[int] = field(default_factory=list)
    finished: list[int] = field(default_factory=list)

    def mark(self, event):
        if event not in self.events:
            self.events.append(event)

    def voice(self, group, day):
        lines = DATA["voices"][group]
        salt = sum(map(ord, group)) + sum(self.loot.values())
        return lines[(day - 1 + (day - 1) // len(lines) + salt) % len(lines)]

    def summary(self, game):
        lines = []
        for event in ("explore", "cache", "search", "wood"):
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
        self.water = self.food = self.health = 100.0
        self.day, self.minute = 1, 0.0
        self.stored_water = self.bandages = 0
        self.waterskin = self.boating = False
        self.signal = 0.0
        self.journal = Journal()
        self.route = []
        self.job = self.queued = None
        self.notice = ""
        self.notice_time = 0
        self.audio_events = []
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
    def weather(self):
        return (0, 0, 1, 0, 2, 0, 1)[(self.day - 1) % 7]

    def tile(self, x, y):
        return self.tiles[x][y]

    def world_position(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        tx, ty = round(x), round(y)
        t = self.tile(tx, ty)
        base, corners = DATA["corners"][0], DATA["corners"][t.kind]
        h = [(base[i][1] - corners[i][1]) / 16 for i in range(4)]
        u, v = x - tx + .5, y - ty + .5
        elevation = h[1] * (1 - u) * (1 - v) + h[2] * u * (1 - v) + h[0] * (1 - u) * v + h[3] * u * v
        return project(x, y, t.height + elevation)

    def fire_rate(self):
        wind = (.15, .4, .8)[self.weather]
        wind += ((self.day * 7 + int(self.minute // 60) * 3) % 5) * .035
        return 1 + .5 * wind + (0, .35, .7)[self.weather]

    def polygon(self, x, y):
        t = self.tile(x, y)
        wx, wy = project(x, y, t.height)
        return [(wx - 27 + px, wy - 29 + py) for px, py in DATA["corners"][t.kind]]

    def neighbors(self, x, y):
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < SIZE and 0 <= ny < SIZE:
                yield nx, ny

    def _generate(self):
        from .terrain import generate
        generate(self)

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
        self.inventory[item] = self.inventory.get(item, 0) + amount
        self.journal.loot[item] = self.journal.loot.get(item, 0) + amount

    def walkable(self, x, y, *, explored=True):
        if not (0 <= x < SIZE and 0 <= y < SIZE):
            return False
        t = self.tile(x, y)
        if explored and not t.seen:
            return False
        if self.boating:
            return t.art == 1 and t.obj not in (36, 37, 40)
        return t.art not in (1, 3) and t.obj not in (25, 26, 27, 28, 34) and t.cache < 0

    def path(self, target, adjacent=False):
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return None
        start = self.position
        goals = set(self.neighbors(*target)) if adjacent else {target}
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
        if self.state not in ("play", "intro", "critical"):
            return
        self.route.clear()
        self.job = self.queued = None

    def finish_intro(self):
        if self.state != "intro":
            return
        from .cinematics import reveal_intro
        reveal_intro(self, complete=True)
        self.state, self.state_time = "play", 0

    def move_to(self, target):
        if self.state != "play" or self.minute >= 720:
            return
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return
        t = self.tile(*target)
        # Selecting an obstacle means approaching it, not standing inside it.
        # Eating/drinking still require an explicit object/action command.
        adjacent = (t.obj in (25, 26, 27, 28, 34, 36, 37) or t.cache >= 0
                    or self.boating and t.art != 1 or t.art == 1 and t.obj == 40)
        route = self.path(target, adjacent=adjacent)
        if route is None:
            self.notify("海面需要乘独木舟前往。" if not self.boating and t.art == 1
                        else "请选择靠海的空地上岸。" if self.boating else "周围没有可通行的路。")
            return
        self.cancel()
        self.route = route

    def keyboard(self, dx, dy, dt):
        if self.state != "play" or self.minute >= 720 or not (dx or dy):
            return False
        self.cancel()
        length = math.hypot(dx, dy)
        wx, wy = dx / length * 42 * dt, dy / length * 42 * dt
        gx, gy = (wx / 28 + wy / 14) / 2, (wy / 14 - wx / 28) / 2
        moved = False
        for ax, ay in ((gx, gy), (gx, 0), (0, gy)):
            nx, ny = self.x + ax, self.y + ay
            cell = round(nx), round(ny)
            if cell[0] != self.position[0] and cell[1] != self.position[1]:
                if not (self.walkable(cell[0], self.position[1]) and self.walkable(self.position[0], cell[1])):
                    continue
            if 0 <= nx < SIZE - .5 and 0 <= ny < SIZE - .5 and self.walkable(*cell):
                self.x, self.y = nx, ny
                moved = True
                break
        if moved:
            self.reveal(2 if self.own(C["ROHFERNROHR"]) else 1)
        return moved

    def shortage(self, costs):
        return "、".join(f"{NAMES.get(i, str(i))}缺{n - self.inventory.get(i, 0)}"
                        for i, n in costs.items() if self.inventory.get(i, 0) < n)

    def request(self, action, target=None, product=-1):
        if self.state != "play" or self.minute >= 720:
            return False
        target = target or self.position
        if not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE) or not self.tile(*target).seen:
            return False
        t = self.tile(*target)
        if action == "build" and t.unfinished:
            if product not in (-1, t.obj):
                self.notify("这里正在建造" + BUILDINGS[t.obj] + "，请选择继续建造或另选空地。")
                return False
            product = t.obj
        if t.unfinished and action in ("light", "board", "eat", "fill"):
            self.notify("请先完成" + BUILDINGS[t.obj] + "的建造。")
            return False
        if self.boating and action not in ("search", "fish", "drink", "land", "rest", "bandage"):
            self.notify("先靠岸，再做这件事。")
            return False
        requirement = {"chop": "ROHAXT", "fish": "ROHANGEL", "hunt": "ROHSCHLEUDER",
                       "open": "ROHHAMMER", "light": "ROHSTREICHHOLZ", "dig": "ROHSCHAUFEL"}.get(action)
        if requirement and not self.own(C[requirement]):
            self.notify("需要先制作" + NAMES[C[requirement]] + "。")
            return False
        duration = {"search": 1.8, "eat": 1.6, "drink": 1.2, "fill": 1.6,
                    "bandage": 1.9, "chop": 4.0, "fish": 4.0, "hunt": 2.5,
                    "open": 2.4, "light": 1.6, "feed": 1.6, "rest": 3,
                    "build": 2.0, "dig": 3, "board": .8, "land": .8, "destroy": 3}.get(action, 2.0)
        problem = ""
        if action == "craft":
            duration = 3 if product in (180, 181) else 5 if product in (C["ROHHAMMER"], C["ROHSCHAUFEL"], C["ROHSTREICHHOLZ"]) else 4
            costs, prerequisite = RECIPES[product]
            if prerequisite and not self.own(prerequisite):
                problem = "先制作" + NAMES[prerequisite]
            elif product == 180 and self.waterskin or product < 180 and self.own(product):
                problem = "已经拥有这件工具。"
            elif product == 181 and self.bandages >= 3:
                problem = "绷带已满。"
            else:
                problem = self.shortage(costs)
        elif action == "eat" and t.obj not in (29, 38):
            problem = "请选中成熟浆果或作物。"
        elif action == "eat" and (t.crop > 0 or t.unfinished):
            problem = "还没长熟，过会儿再来。"
        elif action in ("drink", "fill") and product != 180 and not self.freshwater(t):
            problem = "请选中淡水。"
        elif action == "drink" and product == 180 and self.stored_water <= 0:
            problem = "水壶空了，先去装水。"
        elif action == "fill" and not self.waterskin:
            problem = "需要先制作水壶。"
        elif action == "bandage" and self.bandages <= 0:
            problem = "没有绷带。"
        elif action == "chop" and t.obj not in (25, 26, 27, 28):
            problem = "请选中一棵普通树木。"
        elif action == "open" and t.cache < 0:
            problem = "这里没有漂流补给箱。"
        elif action == "light" and t.obj != 46:
            problem = "请先建造篝火堆。"
        elif action == "feed" and t.obj != 35:
            problem = "火已熄灭，请重新点燃。"
        elif action == "feed" and not (self.own(144) or self.inventory.get(143, 0) >= 2):
            problem = "添柴需要原木1根或树枝2根。"
        elif action == "search" and t.obj in (36, 37) and not self.boating:
            problem = "乘独木舟靠近沉船，就能打捞船上的物资。"
        elif action == "build":
            problem = self.prepare_build(target, product)
        elif action == "fish" and not any(self.tile(*p).art == 1 or 1 <= self.tile(*p).obj <= 24 for p in [target, *self.neighbors(*target)]):
            problem = "需要走到水边钓鱼。"
        elif action == "hunt" and t.obj not in (25, 26, 27, 28, 34):
            problem = "请选择附近的树木。"
        elif action == "board" and (self.boating or t.obj != 40 or t.unfinished):
            problem = "请选中造好的独木舟。"
        elif action == "board" and self.launch_cell(target) is None:
            problem = "船边的水面被挡住了，换一处空旷的海岸。"
        elif action == "land" and (not self.boating or t.art in (1, 3) or t.obj != -1 or t.cache >= 0):
            problem = "请选择空旷岸边。"
        elif action == "destroy" and (t.obj not in BUILDINGS and t.obj != 35 or t.art == 1):
            problem = "请选择要拆除的建筑。"
        if problem:
            self.notify(problem)
            return False
        local = action in ("craft", "bandage", "rest") or action == "drink" and product == 180
        adjacent = (action in ("chop", "hunt", "open", "land")
                    or action in ("drink", "fill") and target != self.position
                    or action == "board" and t.art == 1 or t.obj in (36, 37)
                    or action == "build" and product in (43, 44, 45)
                    or action == "fish" and not self.boating and t.art == 1
                    or action == "search" and (t.cache >= 0 or t.obj in (25, 26, 27, 28, 34)))
        route = [] if local else self.path(target, adjacent=adjacent)
        if route is None:
            self.notify("走不到目标旁边，试试另一侧。")
            return False
        self.cancel()
        task = Job(action, target, duration, product)
        if route:
            self.route, self.queued = route, task
        else:
            self.job = task
        return True

    def launch_cell(self, target):
        # A moored canoe already occupies its launch cell.
        if self.tile(*target).art == 1:
            return target
        return next((p for p in self.neighbors(*target)
                     if self.tile(*p).art == 1 and self.tile(*p).obj == 0), None)

    def prepare_build(self, target, product):
        t = self.tile(*target)
        if t.unfinished:
            return ""
        if product not in BUILDINGS:
            return "请先选择要建造的工程。"
        prerequisite = {38: "ROHEGGE", 40: "ROHAXT", 41: "ROHAXT",
                        43: "ROHHAMMER", 44: "ROHHAMMER", 45: "ROHHAMMER"}.get(product)
        if prerequisite and not self.own(C[prerequisite]):
            return "需要" + NAMES[C[prerequisite]]
        if product == 43 and t.obj != 34 or product == 44 and t.obj != 43 or product == 45 and t.obj != 44:
            return "树屋需要按大树、梯子、平台、树屋的顺序施工。"
        if product not in (43, 44, 45) and (t.art == 1 or t.obj != -1 or t.cache >= 0):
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
        return 1 <= tile.obj <= 24 or tile.obj == 41 and tile.phase == 1 and not tile.unfinished

    def irrigate(self):
        for column in self.tiles:
            for t in column:
                if t.art == 4:
                    t.art = 0
                if t.obj == 41 and not t.unfinished:
                    t.phase = 0
        queue = deque()
        for x in range(1, 59):
            for y in range(1, 59):
                if 1 <= self.tile(x, y).obj <= 24:
                    queue.append((x, y))
        visited = set(queue)
        while queue:
            p = queue.popleft()
            for x in range(p[0] - 1, p[0] + 2):
                for y in range(p[1] - 1, p[1] + 2):
                    if 0 <= x < 60 and 0 <= y < 60 and self.tile(x, y).art == 0:
                        self.tile(x, y).art = 4
            for n in self.neighbors(*p):
                t = self.tile(*n)
                if t.obj == 41 and not t.unfinished and n not in visited:
                    t.phase = 1
                    visited.add(n)
                    queue.append(n)
        self.changed += 1

    def _start_build(self, job):
        t = self.tile(*job.target)
        if not t.unfinished:
            t.obj, t.work = job.product, 6.0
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
            t.work = max(0, t.work - job.duration)
            if t.work <= 0:
                t.phase = 0
                if t.obj == 38:
                    t.crop = 120
                self.journal.finished.append(t.obj)
                self.notify(BUILDINGS[t.obj] + "建好了。")
                self.job = None
                self.changed += 1
                if t.obj == 41:
                    self.irrigate()
            else:
                job.elapsed = 0

    def complete(self):
        job, self.job = self.job, None
        t = self.tile(*job.target)
        action = job.name
        if action == "build":
            self.job = job
            self._start_build(job)
            return
        if action == "craft":
            costs, _ = RECIPES[job.product]
            if self.shortage(costs):
                self.notify(self.shortage(costs))
                return
            for item, count in costs.items():
                self.inventory[item] -= count
            if job.product == 180:
                self.waterskin = True
            elif job.product == 181:
                self.bandages += 1
            else:
                self.inventory[job.product] = 1
            self.journal.made.append(job.product)
            self.notify("制作完成，" + NAMES[job.product] + "。")
        elif action == "search":
            if t.obj in (36, 37):
                if not self.boating:
                    self.notify("需要乘独木舟靠近沉船打捞。")
                    return
                item = C["ROHFERNROHR"] if t.obj == 36 else C["ROHKARTE"]
                if self.own(item):
                    self.notify("这艘沉船已经搜过了。")
                    return
                self.gain(item, 1)
                self.notify("打捞得到" + NAMES[item] + "。")
            else:
                gains = [(self.rng.choice(list(MATERIALS.keys())[::2]), self.rng.randint(1, 2))]
                if t.art in (0, 4):
                    gains.append((self.rng.choice([147, 149]), 1))
                for item, count in gains:
                    self.gain(item, count)
                self.notify("找到 " + "、".join(f"{NAMES[i]} ×{n}" for i, n in gains))
            self.journal.mark("search")
        elif action == "chop":
            t.obj = -1
            self.gain(144, 2)
            self.gain(143, 1)
            self.journal.mark("wood")
            self.notify("收获 原木 ×2，树枝 ×1")
            self.audio_events.append("baumfaellt.wav")
        elif action == "eat":
            self.food = min(100, self.food + (35 if t.obj == 38 else 20))
            t.crop = 90 if t.obj == 29 else 120
            self.journal.mark("food")
            self.notify("吃过东西，饱食增加。")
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
        elif action in ("fish", "hunt"):
            self.food = min(100, self.food + 20)
            self.journal.mark(action)
            self.notify("获得一顿食物，饱食 +20。")
        elif action == "open":
            if t.cache < 0:
                return
            rewards = random.Random(self.seed + t.cache).sample(list(MATERIALS), 3)
            for item in rewards:
                self.gain(item, 2)
            t.cache = -1
            self.journal.mark("cache")
            self.notify("箱中收获 " + "、".join(NAMES[i] + " ×2" for i in rewards))
        elif action == "light":
            t.obj, t.fuel, t.fire_id = 35, 800.0, self.next_fire
            t.offset = None
            self.next_fire += 1
            self.journal.mark("light")
        elif action == "feed":
            if t.obj != 35 or t.fuel <= 0:
                self.notify("赶到时火已熄灭，木材还在。可以重新点燃。")
                return
            item, count, extra = (144, 1, 240) if self.own(144) else (143, 2, 96)
            if self.inventory.get(item, 0) < count:
                self.notify("木材不足，无法添柴。")
                return
            self.inventory[item] -= count
            t.fuel = min(800, t.fuel + extra)
            self.journal.mark("feed")
            self.notify(f"添入{NAMES[item]} ×{count}，火又旺了起来。")
        elif action == "rest":
            self.health = min(100, self.health + 3)
        elif action == "board":
            sea = self.launch_cell(job.target)
            if sea:
                t.obj, t.phase, t.offset = (0 if t.art == 1 else -1), 0, None
                from .cinematics import begin_crossing
                begin_crossing(self, "board", (self.x, self.y), sea)
            else:
                self.notify("水面被挡住了，独木舟仍停在原处。")
        elif action == "land":
            sea = self.position
            self.tile(*sea).obj = 40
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
        self.minute = min(720, self.minute + dt * 2.5)
        self.food = max(0, self.food - dt * .075)
        self.water = max(0, self.water - dt * .10)
        if self.weather:
            self.water = min(100, self.water + dt * .05)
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
            self.route.clear()
            self.job = self.queued = None
            return
        if self.minute >= 660 and not self.dusk_notice:
            self.notify("天色渐暗了，记得留意今晚的住处。")
            self.dusk_notice = True
        growth = 1.4 if self.weather else 1
        has_fire = has_sos = False
        for column in self.tiles:
            for t in column:
                if t.crop > 0 and (t.obj != 38 or t.art == 4):
                    t.crop = max(0, t.crop - dt * growth)
                if t.obj == 42 and not t.unfinished:
                    has_sos = True
                if t.obj == 35:
                    t.fuel = max(0, t.fuel - dt * self.fire_rate())
                    if t.fuel <= 0:
                        t.obj = 46
                        self.changed += 1
                    else:
                        has_fire = True
        self._advance_route(dt)
        if self.job:
            self.job.elapsed += dt
            if self.job.elapsed >= self.job.duration:
                self.complete()
        elif not self.route and self.queued:
            self.job, self.queued = self.queued, None
        if self.state != "play":
            return
        if self.minute >= 720 and not self.job and not self.route:
            if not self.dusk_spoken:
                self.dusk_spoken = True
                self.notify(self.rng.choice(("收工了，明天再接着干。", "忙了一天，该睡一觉了。", "今天就到这里吧。", "听，海浪在催我休息。")))
            self.dusk_wait += dt
            if self.dusk_wait >= 1.8:
                self._nightfall()
        if has_fire and has_sos and self.own(C["ROHFERNROHR"]) and not self.boating:
            self.signal = min(360000, self.signal + dt * 2500 * (1, .65, .3)[self.weather])
        if (self.signal >= 360000 and self.state == "play" and not self.boating
                and not (self.job or self.route or self.queued)
                and getattr(self, "_rescue_attempt", None) != self.changed):
            from .cinematics import start_rescue
            self._rescue_attempt = self.changed
            start_rescue(self)

    def _advance_route(self, dt):
        if not self.route:
            return
        tx, ty = self.route[0]
        start = self.position
        if abs(tx - start[0]) + abs(ty - start[1]) > 1 or not self.walkable(tx, ty, explored=False):
            self.cancel()
            return
        px, py = project(self.x, self.y)
        qx, qy = project(tx, ty)
        length = math.hypot(qx - px, qy - py)
        step = dt * (48 if self.boating else 42)
        if length <= step:
            self.x, self.y = tx, ty
            self.route.pop(0)
            self.reveal(2 if self.own(C["ROHFERNROHR"]) else 1)
        elif length:
            self.x += (tx - self.x) * step / length
            self.y += (ty - self.y) * step / length
            if self.position != start:
                self.reveal(2 if self.own(C["ROHFERNROHR"]) else 1)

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
        if not self.night_health_applied:
            self.health = min(100, self.health + (20 if shelter == 45 else -5 if shelter == 39 else -20))
        self.night_health_applied = False
        self.day += 1
        self.minute = 0
        self.journal = Journal()
        self.dusk_spoken, self.dusk_wait = False, 0
        self.dusk_notice = False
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
        if not (isinstance(game.next_fire, int) and game.next_fire >= 1 and 0 <= game.dusk_wait < 1e9
                and 0 <= game.stored_water <= 3 and 0 <= game.bandages <= 3 and 0 <= game.signal <= 360000
                and 0 <= game.minute <= 720 and isinstance(game.notice, str) and 0 <= game.notice_time <= 60):
            raise ValueError("存档中的补给或时间无效")
        def point(values, *, grid=False):
            return (len(values) == 2 and all(math.isfinite(v) and abs(v) < 10000 for v in values)
                    and (not grid or all(0 <= v < 59.5 for v in values)))
        if (not point(game.treasure) or not point(game.intro_wreck, grid=True)
                or not all(isinstance(i, int) for i in game.intro_wreck)):
            raise ValueError("存档中的岛屿坐标无效")
        if not (0 <= game.water <= 100 and 0 <= game.food <= 100 and 0 <= game.health <= 100 and 0 <= game.minute <= 720):
            raise ValueError("存档中的资源或时间无效")
        states = {"intro", "play", "critical", "dying", "dead", "night", "sleep_enter", "sleep_exit", "crossing",
                  "rescue_walk", "rescue_approach", "rescue_board", "rescue_depart", "credits"}
        if game.state not in states or not math.isfinite(game.state_time) or game.state_time < 0:
            raise ValueError("存档中的动作状态无效")
        game.inventory = {int(k): int(v) for k, v in data["inventory"].items()}
        game.tiles = [[Tile(**t) for t in column] for column in data["tiles"]]
        for column in game.tiles:
            for t in column:
                if not (all(isinstance(i, int) for i in (t.kind, t.art, t.obj, t.height, t.fire_id, t.cache))
                        and 0 <= t.kind <= 12 and 0 <= t.art <= 4 and -1 <= t.obj < 180 and 0 <= t.height <= 20):
                    raise ValueError("存档中的地块数据无效")
                if t.offset is not None and not point(t.offset):
                    raise ValueError("存档中的物件位置无效")
                if not all(math.isfinite(v) for v in (t.phase, t.work, t.fuel, t.crop)):
                    raise ValueError("存档中的建筑数值无效")
                t.remaining = {int(k): int(v) for k, v in t.remaining.items()}
                if any(i not in MATERIALS or n <= 0 or n > 1000 for i, n in t.remaining.items()):
                    raise ValueError("存档中的施工材料无效")
        game.journal = Journal(**data["journal"])
        game.journal.loot = {int(k): int(v) for k, v in game.journal.loot.items()}
        if (not all(isinstance(rows, list) for rows in (game.journal.events, game.journal.made,
                                                        game.journal.worked, game.journal.finished))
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
                if saved_job["name"] == "build" and saved_job["product"] not in BUILDINGS:
                    tile = game.tile(*saved_job["target"])
                    if not tile.unfinished:
                        raise ValueError("存档中的建筑无效")
                    saved_job["product"] = tile.obj
                setattr(game, key, Job(**data[key]))
        game.route = [tuple(p) for p in data["route"]]
        if len(game.route) > 3600 or any(len(p) != 2 or not all(isinstance(n, int) and 0 <= n < 60 for n in p) for p in game.route):
            raise ValueError("存档中的移动路线无效")
        if any(abs(x - u) + abs(y - v) > 1
               for (x, y), (u, v) in zip([game.position] + game.route, game.route)):
            raise ValueError("存档中的移动路线不连续")
        if game.state.startswith("rescue") and not game.rescue or game.state == "crossing" and not game.cinematic:
            raise ValueError("存档缺少演出进度")
        if game.state == "crossing":
            scene = game.cinematic
            if not (scene["kind"] in ("board", "land") and 0 < scene["duration"] <= 10
                    and 0 <= scene["elapsed"] <= scene["duration"]
                    and all(point(scene[k], grid=True) for k in ("start", "end"))):
                raise ValueError("存档中的上下船进度无效")
        if game.state.startswith("rescue") and not all(point(game.rescue[k]) for k in ("ship", "dock", "outer")):
            raise ValueError("存档中的救援位置无效")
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
