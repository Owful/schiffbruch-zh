"""The chart only marks places the player has discovered."""
import pygame as pg

from .model import C


PINS = {
    "淡水": (102, 199, 224), "营地": (255, 204, 129), "独木舟": (184, 224, 202),
    "沉船": (202, 167, 137), "补给箱": (233, 147, 101), "求救标记": (230, 220, 175),
}
GOLD = (244, 207, 140)
INK = (15, 33, 38)


def landmark(tile):
    if tile.unfinished:
        return None
    if tile.cache >= 0:
        return "补给箱"
    if tile.obj in (39, 45):
        return "营地"
    if tile.obj in (36, 37):
        return "沉船"
    return {40: "独木舟", 42: "求救标记"}.get(tile.obj)


def coordinate(x, y, full):
    scale, cx, cy = (10, 640, 360) if full else (1.8, 865, 128)
    return round(cx + (x - y) * scale), round(cy + (x + y - 59) * scale / 2)


def location(pos, full):
    scale, cx, cy = (10, 640, 360) if full else (1.8, 865, 128)
    a, b = (pos[0] - cx) / scale, (pos[1] - cy) * 2 / scale + 59
    target = round((a + b) / 2), round((b - a) / 2)
    return target if all(0 <= n < 60 for n in target) else None


def terrain_layer(game, full):
    """Cache the terrain separately from the moving player and route."""
    scale = 10 if full else 1.8
    layer = pg.Surface((1204, 604) if full else (220, 112), pg.SRCALPHA)
    origin = (38, 58) if full else (755, 72)
    pins = []
    for y in range(60):
        for x in range(60):
            tile = game.tile(x, y)
            sx, sy = coordinate(x, y, full)
            sx, sy = sx - origin[0], sy - origin[1]
            color = (29, 53, 57)
            if tile.seen:
                color = (46, 91, 105) if tile.art == 1 else (185, 157, 110) if tile.art == 2 else (
                    68 + tile.height * 10, 111 + tile.height * 8, 82 + tile.height * 5)
                if 1 <= tile.obj <= 24:
                    color = PINS["淡水"]
                elif 25 <= tile.obj <= 28 or tile.obj == 34:
                    color = (53, 90, 67)
                if name := landmark(tile):
                    pins.append((sx, sy, name))
            pg.draw.polygon(layer, color, [(sx - scale, sy), (sx, sy - scale / 2),
                                           (sx + scale, sy), (sx, sy + scale / 2)])
    for sx, sy, name in pins:
        if full:
            pg.draw.circle(layer, INK, (sx, sy), 5)
        pg.draw.circle(layer, PINS[name], (sx, sy), 4 if full else 2)
    return layer, origin


def draw(app, full=False):
    game = app.game
    key = id(game), game.changed, full
    cache = app.chart_cache
    if full not in cache or cache[full][0] != key:
        cache[full] = key, terrain_layer(game, full)
    surface, origin = cache[full][1]
    app.screen.blit(surface, origin)
    x, y = game.x, game.y
    if game.state == "intro":
        from .cinematics import intro_frame
        x, y = intro_frame(game)["explorer"]
    if full:
        for p in game.route:
            if not game.tile(*p).seen:
                break
            pg.draw.circle(app.screen, GOLD, coordinate(*p, True), 2)
        if game.own(C["ROHKARTE"]) and game.treasure[0] >= 0:
            tx, ty = coordinate(*game.treasure, True)
            for d in (-1, 1):
                pg.draw.line(app.screen, GOLD, (tx - 6, ty - 6 * d), (tx + 6, ty + 6 * d), 3)
    point = coordinate(x, y, full)
    pg.draw.circle(app.screen, INK, point, 8 if full else 4)
    pg.draw.circle(app.screen, GOLD, point, 5 if full else 3)


def overview(app):
    app.screen.fill(INK)
    draw(app, True)
    app.text("岛屿地图", 44, 28, 26, GOLD)
    app.text("点已探索的地块查看该处    ·    M / Esc 返回", 44, 71, 14, (158, 186, 178))
    app.button("回到人物  空格", (937, 29, 158, 42), app.recenter)
    app.button("返回游戏", (1107, 29, 130, 42), app.toggle_map)
    for n, (name, color) in enumerate(PINS.items()):
        x = 52 + n * 125
        pg.draw.circle(app.screen, color, (x, 678), 5)
        app.text(name, x + 13, 666, 15)
    target = location(app.pointer(), True)
    if target and app.game.tile(*target).seen:
        tile = app.game.tile(*target)
        app.text(landmark(tile) or app.describe_tile(tile), 975, 665, 15, GOLD)
        pg.draw.circle(app.screen, GOLD, coordinate(*target, True), 9, 1)
