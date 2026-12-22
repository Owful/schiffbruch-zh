"""Read the Windows x64 C++ save layout and convert into a separate JSON save."""
import ctypes as ct
import math
from pathlib import Path
import struct

from . import beacon
from .model import C, DATA, Game, Job, RECIPES, TOOLS, Tile


class Point(ct.LittleEndianStructure):
    _fields_ = [("x", ct.c_int16), ("y", ct.c_int16)]


class NativeTile(ct.LittleEndianStructure):
    _fields_ = [("kind", ct.c_int16), ("art", ct.c_int16), ("height", ct.c_int16),
                ("marked", ct.c_bool), ("screen_x", ct.c_int16), ("screen_y", ct.c_int16),
                ("walkable", ct.c_bool), ("seen", ct.c_bool), ("walk_time", ct.c_int16),
                ("obj", ct.c_int16), ("reverse", ct.c_bool), ("offset", Point),
                ("phase", ct.c_float), ("stage", ct.c_int16), ("previous", Point),
                ("materials", ct.c_int16 * 180), ("timer", ct.c_float)]


class NativeGuy(ct.LittleEndianStructure):
    _fields_ = [("active", ct.c_bool), ("action", ct.c_int16), ("pos", Point),
                ("previous", Point), ("screen", Point), ("pose", ct.c_int16),
                ("stage", ct.c_int16), ("resources", ct.c_float * 3),
                ("inventory", ct.c_int16 * 180)]


def import_save(source, destination):
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("导入目标必须使用独立文件")
    if [ct.sizeof(NativeTile), ct.sizeof(NativeGuy)] != DATA["sizes"][:2]:
        raise ValueError("此平台的存档结构尺寸不匹配")
    raw = source.read_bytes()
    count = 3600 * ct.sizeof(NativeTile)
    if len(raw) < count + ct.sizeof(NativeGuy) + 144 + 180 * 4:
        raise ValueError("旧存档被截断")
    native = (NativeTile * 3600).from_buffer_copy(raw, 0)
    guy = NativeGuy.from_buffer_copy(raw, count)
    if not (0 <= guy.pos.x < 60 and 0 <= guy.pos.y < 60):
        raise ValueError("旧存档中的人物位置无效")
    if not all(math.isfinite(v) and 0 <= v <= 100 for v in guy.resources):
        raise ValueError("旧存档中的资源数值无效")
    game = Game(0, generate=False)
    game.tiles = [[None] * 60 for _ in range(60)]
    game.river = []
    game.intro_wreck = [guy.pos.x, guy.pos.y]
    game.x, game.y = guy.pos.x, guy.pos.y
    game.water, game.food, game.health = guy.resources
    game.inventory = {i: int(n) for i, n in enumerate(guy.inventory) if n > 0}
    game.state = "play"
    for x in range(60):
        for y in range(60):
            old = native[x * 60 + y]
            if not (0 <= old.kind <= 12 and -1 <= old.obj < 180 and 0 <= old.art <= 4):
                raise ValueError("旧存档中存在无效地块")
            t = Tile(art=old.art, kind=old.kind, height=old.height, obj=old.obj,
                     seen=old.seen, phase=old.phase, reverse=old.reverse, offset=[old.offset.x, old.offset.y])
            if 38 <= t.obj <= 46 and t.phase >= DATA["sprites"][t.obj][5]:
                t.remaining = {i: int(n) for i, n in enumerate(old.materials) if n > 0}
                t.work = max(2, 6 - old.stage / 3)
            if t.obj == 35:
                t.fuel = max(0, 800 * (1 - old.timer))
                t.fire_id = game.next_fire
                game.next_fire += 1
            game.tiles[x][y] = t
            if 1 <= t.obj <= 24:
                game.river.append([x, y])
            if t.obj == 36:
                game.intro_wreck = [x, y]
    offset = count + ct.sizeof(NativeGuy)
    game.boating = bool(raw[offset])
    offset += 1 + 4 + 4 + 1 + 2 + 1
    minute = struct.unpack_from("<h", raw, offset)[0]
    offset += 2 + 16
    game.treasure = list(struct.unpack_from("<hh", raw, offset))
    offset += 4 + 4
    hour, day = struct.unpack_from("<hh", raw, offset)
    if not (0 <= hour <= 12 and 0 <= minute < 60 and day >= 1):
        raise ValueError("旧存档中的日期无效")
    game.day, game.minute = day, hour * 60 + minute
    if guy.action == 6 and guy.stage == 7 and hour == 12:
        game.state = "night"
        game.night_health_applied = True
    if guy.action == 29:
        game.state = "dead" if game.health <= 0 else "dying"
    offset += 4 + 100 + 1 + 180 * 4
    if raw[offset:offset + 4] == b"EXP1":
        waterskin, _, water, bandages, claimed, signal = struct.unpack_from("<5BI", raw, offset + 4)
        if water > 3 or bandages > 3 or signal > 360000:
            raise ValueError("旧存档中的补给记录无效")
        game.waterskin, game.stored_water, game.bandages, game.signal = bool(waterskin), water, bandages, signal
        for i in range(6):
            x, y, _ = struct.unpack_from("<3B", raw, offset + 13 + i * 3)
            if x < 60 and y < 60 and not claimed & (1 << i):
                game.tile(x, y).cache = i
        offset += 31
    if raw[offset:offset + 4] == b"PAC1":
        offset += 6
    if raw[offset:offset + 4] == b"CLK1":
        offset += 8
    if raw[offset:offset + 4] == b"CRF1":
        product, elapsed = struct.unpack_from("<iI", raw, offset + 4)
        product_map = {10000: 180, 10001: 181}
        product = product_map.get(product, product)
        supplies = {10002: ("fill", 1.6), 10003: ("drink", 1.2), 10004: ("bandage", 1.9),
                    10005: ("open", 2.4), 10006: ("feed", 1.6)}
        if product in RECIPES:
            duration = 3 if product >= 180 else 5 if product in (C["ROHHAMMER"], C["ROHSCHAUFEL"], C["ROHSTREICHHOLZ"]) else 4
            game.job = Job("craft", game.position, duration, product, elapsed / 1e6)
        elif product in supplies:
            name, duration = supplies[product]
            game.job = Job(name, game.position, duration, 180 if name == "drink" else -1, elapsed / 1e6)
        offset += 12
    magic = raw[offset:offset + 4]
    if magic in (b"DAY1", b"DAY2", b"DAY3"):
        journal_day, flags = struct.unpack_from("<II", raw, offset + 4)
        offset += 12
        loot_ids = [143, 144, 145, 147, 149, C["ROHFERNROHR"], C["ROHKARTE"], C["ROHSCHAUFEL"], 181, C["ROHSTREICHHOLZ"]]
        if magic != b"DAY1":
            quantities = struct.unpack_from("<10H", raw, offset)
            offset += 20
            if journal_day == game.day:
                game.journal.loot = {i: n for i, n in zip(loot_ids, quantities) if n}
        if magic == b"DAY3":
            quantities = struct.unpack_from("<9H", raw, offset)
            worked, finished = struct.unpack_from("<HH", raw, offset + 18)
            offset += 22
            if journal_day == game.day:
                made_ids = [C[key] for key in TOOLS] + [180, 181]
                game.journal.made = [i for i, n in zip(made_ids, quantities) if n]
                game.journal.worked = [38 + i for i in range(9) if worked & (1 << i)]
                game.journal.finished = [38 + i for i in range(9) if finished & (1 << i)]
        if journal_day == game.day:
            events = {1: "explore", 2: "search", 4: "food", 8: "water", 16: "wood", 128: "cache", 256: "care",
                      512: "fill", 1024: "fish", 2048: "hunt", 4096: "light", 8192: "feed"}
            game.journal.events = [event for bit, event in events.items() if flags & bit]
    if raw[offset:offset + 4] == b"FIR1":
        next_id, entries = struct.unpack_from("<II", raw, offset + 4)
        if not 1 <= next_id <= 1000000 or entries > 3600:
            raise ValueError("旧存档中的火堆编号无效")
        for i in range(entries):
            index, fire_id = struct.unpack_from("<II", raw, offset + 12 + i * 8)
            if index >= 3600 or not 1 <= fire_id < next_id:
                raise ValueError("旧存档中的火堆记录无效")
            game.tile(index % 60, index // 60).fire_id = fire_id
        game.next_fire = next_id
    from .forage import seed_finds
    game.irrigate()
    seed_finds(game)
    from .critters import populate
    populate(game)
    from . import garden,botany
    garden.seed(game)
    botany.seed(game)
    from . import rescue
    rescue.restore(game,{})
    game.clear_old_firepit()
    game.notify("旧版地图、人物、背包、建筑和补给已导入独立旅程。")
    game.changed += 1
    beacon.restore(game,{})
    game.save(destination)
    return game
