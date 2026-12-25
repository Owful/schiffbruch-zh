"""The chart only marks places the player has discovered."""
import pygame as pg

from . import relief, forage, rescue
from .model import C, LAKE
from .terrain import DIRECTIONS, MOUTH, SPRING, flow


PINS = {
    "淡水": (102, 199, 224), "营地": (255, 204, 129), "独木舟": (184, 224, 202),
    "沉船": (202, 167, 137), "补给箱": (233, 147, 101), "求救标记": (230, 220, 175),
    "路标": (255,156,167), "遗物": (199,164,250), "岸灯": (255,233,100), "篝火": (255,128,73),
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
    return {35: "篝火", 40: "独木舟", 42: "求救标记"}.get(tile.obj)


def pin(game,x,y):
    if not game.tile(x,y).seen:
        return None
    if game.lamp_site == (x,y):
        return "岸灯"
    item = game.find_at((x,y))
    if item in forage.STORY:
        return "遗物"
    if item == forage.MARK:
        return "路标"
    return landmark(game.tile(x,y))


def coordinate(x, y, full):
    scale, cx, cy = (10, 640, 360) if full else (1.8, 865, 128)
    return round(cx + (x - y) * scale), round(cy + (x + y - 59) * scale / 2)


def location(pos, full):
    scale, cx, cy = (10, 640, 360) if full else (1.8, 865, 128)
    a, b = (pos[0] - cx) / scale, (pos[1] - cy) * 2 / scale + 59
    target = round((a + b) / 2), round((b - a) / 2)
    return target if all(0 <= n < 60 for n in target) else None


def spot_heights(game):
    """Choose a legible patch of explored land for each plateau's height."""
    candidates = {}
    player = coordinate(game.x, game.y, True)
    reserved = [player]
    if game.own(C["ROHKARTE"]) and game.treasure[0] >= 0:
        reserved.append(coordinate(*game.treasure, True))
    reserved.extend(coordinate(*p, True) for p in game.known_route())
    rows = {}
    for x, col in enumerate(game.tiles):
        for y, t in enumerate(col):
            if not t.seen:
                continue
            sx, sy = coordinate(x, y, True)
            if pin(game,x,y) or 1 <= t.obj <= 24:
                reserved.append((sx, sy))
            elif t.art in (0, 4) and not t.kind and t.height:
                rows[sx, sy] = t.height
    # A centred label occupies about 32 x 16 pixels. Prefer a level area
    # with daylight between the label and a contour, landmark or fog edge.
    for (sx, sy), h in rows.items():
        if any(abs(sx-x)<29 and abs(sy-y)<18 for x,y in reserved):
            continue
        score = 0
        for u in range(-3, 4):
            for v in range(-3, 4):
                if rows.get((sx+10*(u-v),sy+5*(u+v))) == h:
                    score += 1
        if score >= 9:
            candidates.setdefault(h, []).append((score, sx, sy))
    labels = []
    for h in sorted(candidates, reverse=True):
        for _, x, y in sorted(candidates[h], reverse=True):
            if not any(abs(x-u)<60 and abs(y-v)<28 for u,v,_ in labels):
                labels.append((x, y, h))
                break
    return labels


def stream_arc(game, x, y, sx, sy):
    """Join matching edges only. Round bends within the revealed diamond."""
    tile = game.tile(x, y)
    ends = []
    for index, direction in enumerate(flow(tile)):
        end = sx, sy
        if direction is not None:
            dx, dy = DIRECTIONS[direction]
            u, v = x+dx, y+dy
            if 0 <= u < 60 and 0 <= v < 60:
                other = game.tile(u, v)
                if other.seen and ((direction+2) % 4 == flow(other)[1-index]
                                   or (index == 1 and tile.obj in MOUTH and other.art == 1)):
                    end = sx + 5*(dx-dy), round(sy + 2.5*(dx+dy))
        ends.append(end)
    a, b = ends
    return [a, relief.blend(a, (sx, sy), .67), relief.blend(b, (sx, sy), .67), b]


def terrain_layer(game, full, contours=False):
    """Cache the terrain separately from the moving player and route."""
    scale = 10 if full else 1.8
    layer = pg.Surface((1204, 604) if full else (220, 112), pg.SRCALPHA)
    origin = (38, 58) if full else (755, 72)
    pins = []
    ridges=[]
    rivers=[]
    woods=[]
    for y in range(60):
        for x in range(60):
            tile = game.tile(x, y)
            sx, sy = coordinate(x, y, full)
            sx, sy = sx - origin[0], sy - origin[1]
            pts=[(sx-scale, sy), (sx, sy-scale/2), (sx+scale, sy), (sx, sy+scale/2)]
            color = (30, 52, 56)
            if tile.seen:
                color = (36, 82, 100) if tile.art==1 else relief.level(relief.MAP, tile.height)
                if tile.art == LAKE:
                    color = PINS["淡水"]
                elif full and not contours and tile.art==4 and not tile.kind:
                    color = relief.blend(color,(79,173,123),.63)
                if tile.kind and tile.art!=1:
                    high=relief.level(relief.MAP, tile.height+1)
                    color=relief.blend(color,high,.5)
                    if full:
                        ridges.append((pts,tile.kind,relief.level(relief.MAP,tile.height),high))
                if 1 <= tile.obj <= 24:
                    if full:
                        rivers.append((stream_arc(game, x, y, sx, sy), tile))
                    else:color=PINS["淡水"]
                elif full and not contours and (25<=tile.obj<=28 or tile.obj==34):
                    woods.append((sx,sy,relief.blend(color,INK,.42)))
                if name := pin(game,x,y):
                    pins.append((sx, sy, name))
            pg.draw.polygon(layer,color,pts)
    for pts,kind,lo,high in ridges:
        relief.slope_paint(layer,pts,kind,lo,high,True)
    if contours:
        for pts,kind,lo,high in ridges:
            relief.contour(layer,pts,kind,INK)
    for x,y,c in woods:
        pg.draw.polygon(layer,c,[(x,y-2),(x-2,y+1),(x+2,y+1)])
    for color, size in [((25, 95, 108), 6), (PINS["淡水"], 3)]:
        for points, _ in rivers:
            pg.draw.lines(layer, color, False, points, size)
            for p in points:
                pg.draw.circle(layer, color, p, size//2)
    for points, tile in rivers:
        a, b = points[0], points[-1]
        if tile.obj in SPRING:
            pg.draw.circle(layer, INK, a, 5)
            pg.draw.circle(layer, (185, 242, 239), a, 3)
        elif contours and tile.kind and abs(b[0]-a[0]) == 10:
            x, y = relief.blend(a, b, .5)
            dx, dy = (b[0]-a[0]) / 2, (b[1]-a[1]) / 2
            tip = [(x+dx, y+dy), (x-dx*.6-dy, y-dy*.6+dx*.7),
                   (x-dx*.6+dy, y-dy*.6-dx*.7)]
            pg.draw.polygon(layer, (241, 255, 242), tip)
            pg.draw.polygon(layer, (26, 82, 94), tip, 1)
    for sx, sy, name in pins:
        if full:
            pg.draw.circle(layer, INK, (sx, sy), 5)
        pg.draw.circle(layer, PINS[name], (sx, sy), 4 if full else 2)
    return layer, origin


def draw(app, full=False):
    game = app.game
    contours=full and getattr(app,"contours",False)
    key = id(game), game.changed, full, contours
    if full:
        key += (game.position, tuple(game.route))
    cache = app.chart_cache
    if full not in cache or cache[full][0] != key:
        cache[full] = key, terrain_layer(game, full, contours)
        if full:
            app.spot_heights = spot_heights(game)
    surface, origin = cache[full][1]
    app.screen.blit(surface, origin)
    x, y = game.x, game.y
    if game.state == "intro":
        from .cinematics import intro_frame
        x, y = intro_frame(game)["explorer"]
    if full:
        for cx, cy, h in app.spot_heights:
            if abs(app.pointer()[0]-cx)<32 and abs(app.pointer()[1]-cy)<15:
                continue
            label=app.assets.font(13).render(f"{h*relief.METRES} 米",True,INK)
            box=label.get_rect(center=(cx,cy))
            pg.draw.rect(app.screen,relief.level(relief.MAP,h),box.inflate(6,1),border_radius=3)
            app.screen.blit(label,box)
        for p in game.known_route():
            pg.draw.circle(app.screen, GOLD, coordinate(*p, True), 2)
        if game.own(C["ROHKARTE"]) and game.treasure[0] >= 0:
            tx, ty = coordinate(*game.treasure, True)
            for d in (-1, 1):
                pg.draw.line(app.screen, GOLD, (tx - 6, ty - 6 * d), (tx + 6, ty + 6 * d), 3)
    mark = rescue.destination(game) if game.state=="play" else None
    if mark:
        mx,my = coordinate(*mark,full)
        if full and game.bay:
            rim = [coordinate(mark[0]+dx,mark[1]+dy,True)
                   for dx,dy in ((5,0),(4,3),(3,4),(0,5),(-3,4),(-4,3),(-5,0),
                                 (-4,-3),(-3,-4),(0,-5),(3,-4),(4,-3))]
            pg.draw.lines(app.screen,(113,206,181),True,rim,2)
        h = 21 if full else 9
        pg.draw.line(app.screen,INK,(mx,my),(mx,my-h),3)
        pg.draw.line(app.screen,GOLD,(mx,my),(mx,my-h))
        flag = [(mx,my-h),(mx+int(.83*h),my-int(.79*h)),(mx,my-h//2)]
        pg.draw.lines(app.screen,INK,True,flag,3)
        pg.draw.polygon(app.screen,GOLD,flag)
        if full:
            app.text("接船湾",46,272,19,GOLD)
            app.text(rescue.course(game),46,302,15)
            app.text("金旗周围 5 格内，\n离海不超过 2 格处点前灯。",46,338,14,(172,200,187),208)
    if full and game.state=="play":
        for q in game.observations:
            px,py = coordinate(*q,True)
            pg.draw.polygon(app.screen,INK,[(px-9,py+5),(px,py-9),(px+9,py+5)])
            pg.draw.polygon(app.screen,(135,236,207),[(px-6,py+3),(px,py-6),(px+6,py+3)])
        if (not game.surveyed or game.rechart) and game.own(C["ROHFERNROHR"]) and rescue.has_chart(game):
            app.text(f"辨礁   {len(game.observations)} / {rescue.VIEWS}",46,272,19,GOLD)
            app.text("沿不同海岸登高，按 R 举镜。",46,307,14)
            app.text("青色山形标出已观测的地方。\n按 H 看看周围的地势。",46,337,14,(172,200,187),208)
    point = coordinate(x, y, full)
    pg.draw.circle(app.screen, INK, point, 8 if full else 4)
    pg.draw.circle(app.screen, GOLD, point, 5 if full else 3)


def overview(app):
    app.screen.fill(INK)
    draw(app, True)
    app.text("岛屿地图", 44, 28, 26, GOLD)
    app.text("点已探索的地块查看该处    ·    M / Esc 返回", 44, 71, 14, (158, 186, 178))
    app.button("等高线 H", (805,29,119,42), app.toggle_contours, active=app.contours)
    app.button("回到人物  空格", (937, 29, 158, 42), app.recenter)
    app.button("返回游戏", (1107, 29, 130, 42), app.toggle_map)
    muted=(161,188,180)
    relief.peak_icon(app.screen,45,116,GOLD)
    app.text("海拔",79,111,16,GOLD)
    app.text(f"每级高差 {relief.METRES} 米",128,114,13,muted)
    for i in range(4):
        x=45+(i%2)*127
        y=152+(1-i//2)*31
        pg.draw.polygon(app.screen,relief.MAP[i],[(x,y+8),(x+13,y+1),(x+26,y+8),(x+13,y+15)])
        app.text(f"{relief.NAMES[i]}  {i*relief.METRES} 米",x+33,y-3,14)
    app.text("人物脚下",48,565,15,muted)
    if app.contours:
        app.text("圆点标出山泉，水中箭头指向下游", 46, 216, 13, muted)
    app.text(f"{relief.metres(app.game.elevation())} 米",48,588,24,GOLD)
    for n, (name, color) in enumerate(PINS.items()):
        x = 52 + n * 125
        pg.draw.circle(app.screen, color, (x, 678), 5)
        app.text(name, x + 13, 666, 15)
    target = location(app.pointer(), True)
    if target and app.game.tile(*target).seen:
        tile = app.game.tile(*target)
        info=forage.NAMES.get(app.game.find_at(target)) or pin(app.game,*target) or app.describe_tile(tile)
        app.text(info,987,562,16,GOLD)
        height=relief.target_metres(app.game, target)
        app.text(f"海拔 {height} 米   ·   {relief.relative(app.game,target)}",987,592,15)
        if tile.kind:
            app.text(f"坡面 {relief.height_range(tile)}    上坡方向",987,622,14,muted)
            relief.arrow(app.screen,(1190,632),tile.kind)
        pg.draw.circle(app.screen, INK, coordinate(*target, True), 10, 3)
        pg.draw.circle(app.screen, GOLD, coordinate(*target, True), 9, 1)
    else:
        app.text("指向已探索的位置，查看海拔和高差",968,622,15,muted)
