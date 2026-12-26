"""pygame frontend for Stillshore. Simulation remains in model.py."""
from __future__ import annotations

import argparse
import math
import os
import json
from pathlib import Path
import sys
import time

import pygame as pg

from . import __version__, activities, actor, chart, critters, flora, foley, forage, habitats, keepsakes, relief, scenery, wildlife
from . import beacon, dusk, ecology, hearth, rhythm, seasons, shorelight, woodland, waters, garden
from .model import BUILDINGS, BUILD_WORK, C, DATA, FIREPITS, Game, LAKE, MATERIALS, NAMES, RECIPES, TIMBER, TREES, TRUNKS, craft_seconds, project, unproject
from . import canoe, quickbar, botany, fuel, encounters, soundtrack, rescue, voyage, sailboat, handfish, fishtrack, timing
from .actionbar import ActionBar
from .journeys import backups, describe, snapshot
from .title import Shore
from .paths import ASSET_ROOT, SAVE_ROOT

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ASSET_ROOT
BG, CARD, GOLD, TEXT, MUTED = (16, 37, 42), (26, 48, 52), (224, 197, 139), (222, 234, 224), (145, 170, 161)

LABELS = {"ashore":"游回岸边","swim":"下水游泳","scoop":"徒手捞鱼  F","search": "搜索周围", "eat": "吃东西", "drink": "喝淡水", "fill": "装满水壶",
          "chop": "砍伐树木", "fish": "钓鱼", "hunt": "捕鸟", "open": "砸开补给", "beacon": "修建岸灯",
          "light": "点燃篝火", "feed": "添加燃料", "build": "继续建造", "rest": "休息片刻",
          "board": "登上独木舟", "land": "靠岸", "dig": "挖掘宝藏", "bandage": "使用绷带", "destroy": "拆除建筑"}


class Assets:
    def __init__(self):
        self.sheets = {}
        self.frames = {}
        self.fonts = {}
        for key, name in DATA["surfaces"].items():
            surface = pg.image.load(str(ASSETS / "images" / name))
            if int(key) in (3, 6, 13, 14):
                self.grade(surface)
            surface = surface.convert()
            surface.set_colorkey((255, 0, 255))
            self.sheets[int(key)] = surface

    @staticmethod
    def grade(surface):
        def color(value):
            r, g, b = value[:3]
            if b > r * 5 // 4 and b > g * 6 // 5:
                return 26 + r * 18 // 100, 75 + g * 32 // 100 + b * 10 // 100, 87 + b * 25 // 100
            if g > r * 6 // 5 and g > b * 6 // 5:
                return 42 + r * 34 // 100, 47 + g * 48 // 100, 43 + b * 31 // 100
            if r > 150 and g > 140 and b < min(r, g) * 55 // 100:
                return 111 + r * 37 // 100, 106 + g * 32 // 100, 111 + b * 31 // 100
            return r, g, b
        if surface.get_bitsize() == 8:
            surface.set_palette([color(c) for c in surface.get_palette()])
        else:
            pixels = pg.PixelArray(surface)
            for x in range(surface.get_width()):
                for y in range(surface.get_height()):
                    pixels[x, y] = surface.map_rgb(color(surface.unmap_rgb(pixels[x, y])))
            del pixels

    def font(self, size):
        if size not in self.fonts:
            font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc"
            self.fonts[size] = pg.font.Font(str(font) if font.exists() else pg.font.match_font("notosanscjk,wenquanyi"), size)
        return self.fonts[size]

    def sprite(self, item, frame=0, *, construction=False):
        meta = DATA["sprites"][item]
        surface, x, y, width, height, count = meta[:6]
        frame = int(frame) if construction else int(frame) % max(1, count)
        key = item, frame
        if key not in self.frames:
            if surface not in self.sheets or width <= 0 or height <= 0:
                return None
            sheet = self.sheets[surface]
            rectangle = pg.Rect(x, y + frame * height, width, height)
            if not sheet.get_rect().contains(rectangle):
                return None
            self.frames[key] = sheet.subsurface(rectangle).copy()
        return self.frames[key]


class Audio:
    def __init__(self, folder=SAVE_ROOT):
        self.enabled = pg.mixer.get_init() is not None
        self.sounds = {}
        self.last_job = None
        self.last_cue_time = -1.
        self.takes = {}
        self.step_time = 0
        self.mix = {"音乐": .55, "环境": .68, "动作": .8}
        # SDL quantizes volume to 1/128. Accumulate sub-step changes here
        # so a fade can start from silence even at high frame rates.
        self.ambient_levels = [0.0] * 6
        self.cricket_level = 0.
        self.music_level = 0.0
        self.last_position = None
        self.bird_time = 4.
        self.wind = self.leaves = 0.
        self.settings_path = Path(folder) / "audio.json"
        if self.settings_path.exists():
            try:
                saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
                self.mix.update({key: max(0, min(1, float(saved[key]))) for key in self.mix})
            except (ValueError, OSError, KeyError, TypeError):
                pass
        if self.enabled:
            self.sounds["归岸风铃"] = pg.mixer.Sound(file=keepsakes.chime())
            for long,name in enumerate(voyage.NOTES):
                self.sounds[name] = pg.mixer.Sound(file=keepsakes.lantern(long))
            for path in (ASSETS / "sounds").iterdir():
                if path.suffix.lower() in ('.ogg','.wav') and not path.name.startswith('score_'):
                    self.sounds[path.name] = pg.mixer.Sound(str(path))
            pg.mixer.set_num_channels(17)
            self.sounds["夜虫"] = pg.mixer.Sound(file=keepsakes.crickets())
            pg.mixer.Channel(9).set_volume(0)
            pg.mixer.Channel(9).play(self.sounds["夜虫"], loops=-1)
            for channel, name in enumerate(("brandung.ogg", "wald.ogg", "rain.ogg", "feuer.ogg", "fluss.ogg", "sturm.ogg")):
                pg.mixer.Channel(channel).play(self.sounds[name], loops=-1)
                pg.mixer.Channel(channel).set_volume(0)
            self.score = soundtrack.Score()
            for i,clip in enumerate(("breeze.ogg","rustle.ogg"),12):
                channel = pg.mixer.Channel(i)
                channel.set_volume(0)
                channel.play(self.sounds[clip],loops=-1)

    def effect(self, name):
        if self.enabled and name in self.sounds:
            channel = pg.mixer.Channel(16 if name=='prize.ogg' else 8)
            channel.set_volume((.32 if name=='prize.ogg' else .65)*self.mix['动作'])
            channel.play(self.sounds[name])

    def update(self, game, dt, paused):
        if not self.enabled:
            return
        nearby = {"sea": 0, "trees": 0, "fire": 0, "river": 0}
        cx, cy = game.position
        for x in range(max(0, cx - 8), min(60, cx + 9)) if not paused else ():
            for y in range(max(0, cy - 8), min(60, cy + 9)):
                tile = game.tile(x, y)
                if not tile.seen:
                    continue
                strength = max(0, 1 - math.hypot(x - game.x, y - game.y) / 8)
                if tile.obj==35:
                    strength *= min(1,.34+.132*fuel.stage(tile))
                key = "sea" if tile.art == 1 else "river" if tile.art == LAKE or 1 <= tile.obj <= 24 else "trees" if 25 <= tile.obj <= 34 else "fire" if tile.obj == 35 else None
                if key:
                    nearby[key] = max(nearby[key], strength)
        gain = 0 if paused else .5 * self.mix["环境"]
        night = seasons.light(game.season,game.minute)[1]
        snow = game.season==seasons.WINTER
        targets = (nearby["sea"] * .65, nearby["trees"] * .4*(1-night)*(.18 if snow else 1),
                   .8 if game.weather and not snow else 0, nearby["fire"], nearby["river"] * .8,
                   .6 if game.weather == 2 and not snow else 0)
        for index, target in enumerate(targets):
            target *= gain
            self.ambient_levels[index] += (target - self.ambient_levels[index]) * min(1, dt * 2)
            pg.mixer.Channel(index).set_volume(self.ambient_levels[index])
        chorus = .31 * gain * seasons.insects(game) if game.state=="play" else 0
        self.cricket_level += (chorus-self.cricket_level)*min(1,dt*2)
        pg.mixer.Channel(9).set_volume(self.cricket_level)
        volume = (0 if paused else .08 if game.state == "night" else .3-.16*night) * self.mix["音乐"]
        self.music_level += (volume - self.music_level) * min(1, dt)
        self.score.update(game,dt,paused,self.music_level)
        self.wind += ((.044+.05*game.weather)*gain-self.wind)*min(1,dt)
        self.leaves += (nearby["trees"]*.092*gain-self.leaves)*min(1,dt*2)
        pg.mixer.Channel(12).set_volume(self.wind)
        pg.mixer.Channel(13).set_volume(self.leaves)
        if not paused:
            self.bird_time -= dt
            if self.bird_time<=0 and nearby["trees"]>.2 and not game.weather and night<.2 and not snow:
                self.bird_time = 16+int(game.minute)%22
                channel = pg.mixer.Channel(14)
                v = gain*nearby["trees"]*.135
                channel.set_volume(v,v*.72)
                channel.play(self.sounds["birdcall.ogg"])
        point = game.x,game.y
        if not paused and game.state=="play" and self.last_position and not game.boating:
            stride = math.dist(point,self.last_position)
            self.step_time += min(1,stride)
            if stride and self.step_time>.67:
                self.step_time = 0
                surface = foley.surface(game,game.position)
                clip = "splash" if game.swimming else "sandstep" if surface=="sand" else "rockstep" if surface=="rock" else "leafstep"
                channel = pg.mixer.Channel(15)
                channel.set_volume(self.mix["动作"]*(.045 if game.sneaking else .095))
                channel.play(self.sounds[clip+".ogg"])
        self.last_position = point
        job = game.job if not paused else None
        if job is not self.last_job:
            last = self.last_job
            forest = last and (last.name=="chop" or last.name=="search" and game.tile(*last.target).obj in TREES)
            for index in (6,7):
                channel = pg.mixer.Channel(index)
                if not paused and forest:
                    channel.fadeout(65)
                else:
                    channel.stop()
            self.last_job = job
            if job:
                take = self.takes.get(job.name,0)
                self.takes[job.name] = take+1
                self.cues = foley.cues(game,job,take)
                # Joining a resumed action must not replay all earlier impacts.
                self.last_cue_time = job.elapsed-dt-.001
        if job:
            now = job.elapsed
            if now<self.last_cue_time:  # Next stage of the same construction.
                self.last_cue_time = -.001
            if job.duel.get("broken") and now-self.last_cue_time>dt+.01:
                self.last_cue_time = now  # Skip the discarded part of the fight.
            for when,name,gain,channel in self.cues:
                if self.last_cue_time<when<=now and name in self.sounds:
                    track = pg.mixer.Channel(channel)
                    dx,dy = job.target[0]-game.x,job.target[1]-game.y
                    pan = max(-.5,min(.5,(dx-dy)*.13))
                    distance = math.hypot(dx,dy) if job.name not in ("bandage","use","rest") else 0
                    strength = gain*self.mix["动作"]/(1+distance*.13)
                    track.set_volume(strength*(1-pan),strength*(1+pan))
                    track.play(self.sounds[name])
            self.last_cue_time = now
        while game.audio_events:
            self.effect(game.audio_events.pop(0))

    def adjust(self, key, amount):
        self.mix[key] = max(0, min(1, self.mix[key] + amount))
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.settings_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.mix, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.settings_path)


class App:
    def __init__(self, save_dir=None, seed=None):
        pg.mixer.pre_init(44100, -16, 2, 2048)
        pg.init()
        pg.display.set_caption(f"余岸 Stillshore · Python {__version__}")
        pg.display.set_icon(pg.image.load(str(ASSETS / "images/Stillshore.png")))
        self.window = pg.display.set_mode((1280, 720), pg.RESIZABLE)
        pg.key.stop_text_input()
        if sys.platform == "win32" and pg.display.get_driver() == "windows":
            import ctypes
            # pythonw may inherit the launcher's hidden console startup state.
            ctypes.windll.user32.ShowWindow(pg.display.get_wm_info()["window"], 5)
            ctypes.windll.imm32.ImmAssociateContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            ctypes.windll.imm32.ImmAssociateContext(pg.display.get_wm_info()["window"], None)
        self.screen = pg.Surface((1280, 720))
        self.scene = pg.Surface((960, 600))
        self.save_dir = Path(save_dir) if save_dir else SAVE_ROOT
        self.assets, self.audio = Assets(), Audio(self.save_dir)
        self.shore = Shore(self.assets, BG)
        self.first_season = seasons.SPRING
        self.game = Game(seed)
        self.clock = pg.time.Clock()
        self.native_keys = None
        self.processed_keys = set()
        self.reel_mouse = None
        self.shortcut_times = {}
        if sys.platform == "win32" and pg.display.get_driver() == "windows":
            from .keyboard import WindowsKeys
            mapping = {getattr(pg, "K_" + letter): ord(letter.upper()) for letter in "wasdmebicjkhfr12"}
            mapping.update({pg.K_LSHIFT: 160, pg.K_RSHIFT: 161})
            mapping.update({pg.K_TAB: 9, pg.K_ESCAPE: 27, pg.K_F5: 116, pg.K_SPACE: 32, pg.K_UP: 38, pg.K_DOWN: 40, pg.K_LEFT: 37, pg.K_RIGHT: 39})
            self.native_keys = WindowsKeys(pg.display.get_wm_info()["window"], mapping)
        self.running = True
        self.menu = "start"
        self.active_journey = False
        self.backup_paths = []
        self.backup_labels = {}
        self.backup_page = 0
        self.walking = False
        self.transplant = False
        self.tab = "行动"
        self.reset_notes()
        self.handwork = False
        self.selected = self.game.position
        self.zoom = 1.5
        self.camera = list(self.focus_position())
        self.buttons = []
        self.hitboxes = []
        self.scroll = 0
        self.fire_scroll = 0
        self.actionbar = ActionBar()
        self.focus_object = self.lock_object = self.fuel_order = self.auto_selected = None
        self.frame_dt = 0
        self.autosave_time = 0
        self.journal_scroll = 0
        self.journal_max_scroll = 0
        self.map_open = False
        self.dragging = False
        self.focused = True
        self.elapsed = 0.0
        self.direction = 53
        self.save_path = self.save_dir / "journey.json"
        self.saved_summary = describe(self.save_path, current=True) if self.save_path.exists() else ""
        self.save_error = ""
        self.terrain_key = None
        self.terrain = pg.Surface((1, 1))
        self.chart_cache = {}
        self.contours = False
        self.preview_key = None
        self.preview_steps = ()

    def text(self, text, x, y, size=16, color=TEXT, max_width=None):
        font = self.assets.font(size)
        if max_width is None:
            self.screen.blit(font.render(str(text), True, color), (x, y))
            return y + font.get_linesize()
        line = ""
        for char in str(text):
            if char == "\n" or line and font.size(line + char)[0] > max_width:
                self.screen.blit(font.render(line, True, color), (x, y))
                y += font.get_linesize()
                line = "" if char == "\n" else char
            else:
                line += char
        if line:
            self.screen.blit(font.render(line, True, color), (x, y))
            y += font.get_linesize()
        return y

    def button(self, label, rect, callback, enabled=True, opacity=1, *, active=False, icon=None):
        rectangle = pg.Rect(rect)
        hover = rectangle.collidepoint(self.pointer())
        color = (47, 85, 79) if active else (40, 69, 69) if hover and enabled else CARD
        image = pg.Surface(rectangle.size, pg.SRCALPHA)
        pg.draw.rect(image, color, image.get_rect(), border_radius=3)
        if active:
            pg.draw.line(image, GOLD, (10, rectangle.h - 2), (rectangle.w - 11, rectangle.h - 2), 2)
        if icon in forage.NAMES and icon not in MATERIALS:
            keepsakes.draw_icon(image,icon,23,rectangle.h//2)
        elif icon is not None and (sprite := self.assets.sprite(icon)):
            picture = pg.transform.scale_by(sprite, min(26 / sprite.get_width(), 26 / sprite.get_height()))
            image.blit(picture, picture.get_rect(center=(24, rectangle.h // 2)))
        caption = self.assets.font(16).render(label, True, GOLD if active else TEXT if enabled else (125, 149, 145))
        image.blit(caption, (45 if icon is not None else 12, (rectangle.h - caption.get_height()) // 2))
        image.set_alpha(round(opacity * 255))
        self.screen.blit(image, rectangle)
        hit_rect = rectangle.clip(self.screen.get_clip())
        self.buttons.append((hit_rect, callback, enabled))

    def pointer(self):
        return self.logical_point(pg.mouse.get_pos())

    def logical_point(self, position):
        x, y = position
        width, height = self.window.get_size()
        scale = min(width / 1280, height / 720)
        w, h = max(1, round(1280 * scale)), max(1, round(720 * scale))
        return ((x - (width - w) // 2) * 1280 / w, (y - (height - h) // 2) * 720 / h)

    def to_screen(self, wx, wy):
        ox, oy = self.view_origin()
        return wx * self.zoom + ox, wy * self.zoom + oy

    def view_origin(self):
        # Snap the shared map origin once. Ground, objects, outlines and picking
        # must use this same transform, including at fractional camera positions.
        return round(480 - self.camera[0] * self.zoom), round(360 - self.camera[1] * self.zoom)

    def world_pointer(self, pos):
        ox, oy = self.view_origin()
        return (pos[0] - ox) / self.zoom, (pos[1] - oy) / self.zoom

    def visible_tile(self, x, y):
        if self.game.state.startswith("rescue"):
            # Keep the launch on water throughout the cutscene. A temporary
            # sea layer leaves the explored area and the saved island intact.
            return self.game.tile(x,y).art==1 or self.game.tile(x,y).seen
        return self.game.tile(x, y).seen

    def focus_position(self):
        if self.game.state == "intro":
            from .cinematics import intro_frame
            scene = intro_frame(self.game)
            return scene["ship"] or scene["actor"]
        return self.game.world_position()

    def pick(self, pos):
        wx, wy = self.world_pointer(pos)
        gx, gy = unproject(wx, wy)
        # Height shifts both inverse coordinates by the same amount. Test
        # the narrow diagonal band that can contain the pointer, even on
        # tall imported islands. Frontmost surfaces win at a shared edge.
        for y in range(min(59, round(gy) + 13), max(-1, round(gy) - 2), -1):
            mx = round(y + gx - gy)
            for x in range(min(59, mx + 1), max(-1, mx - 2), -1):
                if not self.game.tile(x, y).seen:
                    continue
                surface_y = 29 + 14*(x+y) - 16*self.game.tile(x,y).height
                if not surface_y-30 <= wy <= surface_y+15:
                    continue
                polygon = self.game.polygon(x, y)
                crosses = [(polygon[(i + 1) % 4][0] - p[0]) * (wy - p[1]) - (polygon[(i + 1) % 4][1] - p[1]) * (wx - p[0]) for i, p in enumerate(polygon)]
                if all(value >= 0 for value in crosses) or all(value <= 0 for value in crosses):
                    return x, y
        return None

    def build_terrain(self):
        # Align the cached patch to multiples of ten world pixels. All zoom
        # steps are tenths, so the origin and size scale to exact whole pixels.
        x0 = math.floor((self.camera[0] - 480 / self.zoom) / 100) * 100
        y0 = math.floor((self.camera[1] - 296 / self.zoom) / 100) * 100
        heights = getattr(self, "contours", False)
        season = self.game.season
        key = id(self.game), self.game.changed, x0, y0, round(self.zoom, 4), heights, season, waters.flow(self.game), self.game.state.startswith("rescue")
        if key == self.terrain_key:
            return
        self.terrain_key = key
        w = math.ceil((960 / self.zoom + 110) / 10) * 10
        h = math.ceil((594 / self.zoom + 110) / 10) * 10
        if self.terrain.get_size() != (w, h):
            self.terrain = pg.Surface((w, h))
        self.terrain.fill(BG)
        sheet = self.assets.sheets[3]
        roots = []
        cover, banks = [], []
        self.glints, self.waves = [], []
        for y in range(60):
            for x in range(60):
                t = self.game.tile(x, y)
                if not self.visible_tile(x, y):
                    continue
                wx, wy = project(x,y,t.height)
                u, v = wx - 28 - x0, wy - 30 - y0
                if u < -57 or u >= w or v < -45 or v >= h:
                    continue
                n = scenery.variation(self.game.seed, x, y)
                if t.art in (1, LAKE) and not t.kind:
                    lake = t.art == LAKE
                    mask = scenery.shore_mask(self.game, x, y)
                    self.terrain.blit(scenery.water(lake,mask,n%12),(u,v))
                    if mask and not lake:
                        self.waves.extend((wx,wy,d) for d in range(4) if mask & (1<<d))
                    if n%4 or lake:
                        self.glints.append((wx+n%21-12,wy+n//41%9-4,n,lake))
                elif (t.art in (0, 4) and (t.kind or t.height)) or (t.art == 2 and not t.kind):
                    zone = habitats.zone(self.game.seed,x,y,t)
                    plain = not heights and not t.kind and t.height > 0
                    relief.paint(self.terrain,t,x,y,(u,v),heights,None if plain else zone,season)
                    if plain:
                        edges = habitats.adjacent_zones(self.game,x,y,zone)
                        self.terrain.blit(relief.transition(zone,*edges,season),(u,v+16))
                        if t.art == 4:
                            mask = sum(1<<k for k,h in enumerate(edges) if h==habitats.MARSH)
                            self.terrain.blit(relief.bank_soil(mask,n%6),(u,v+16))
                    if not heights and (t.obj < 0 or t.obj in TREES) and not self.game.find_at((x,y)):
                        fx, fy = self.game.world_position(x,y)
                        if not t.kind or (zone == habitats.ROCK and n%3) or n%4 == 0:
                            stamp = scenery.cover(zone,n%64,t.obj >= 0 or t.cache >= 0,season,(x,y) in self.game.flowers and t.obj==-1)
                            if (x,y) in self.game.flowers and t.obj==-1:
                                stamp = botany.portrait(stamp,botany.stage(self.game,(x,y)))
                            cover.append((stamp,(round(fx-x0)-24,round(fy-y0)-20)))
                    if not heights and t.obj==-1 and t.cache<0 and not self.game.find_at((x,y)):
                        items = ecology.stock(self.game,(x,y))
                        if items:
                            fx,fy = self.game.world_position(x,y)
                            cover.append((scenery.traces(items,n%12),(round(fx-x0)-22,round(fy-y0)-12)))
                    if 1 <= t.obj <= 18 and t.offset is None:
                        banks.append((scenery.riverbed(t.obj,t.reverse,scenery.river_keys(self.game,x,y),waters.flow(self.game)),(u,v)))
                else:
                    sx, sy = t.kind * 54, 176 if t.art == 0 else 0
                    if t.art in (1, 2, 3) and t.kind == 0:
                        sx, sy = (t.art - 1) * 54, 132
                    self.terrain.blit(sheet, (u+1,v+1), (sx, sy, 54, 44))
                if t.obj in TRUNKS or t.obj in (29, 39):
                    if t.obj in TRUNKS:
                        root = self.game.world_position(*self.game.tree_root(x, y))
                    elif t.obj == 29:
                        root = self.game.bush_root(x,y)
                    elif t.offset is not None:
                        meta = DATA["sprites"][t.obj]
                        root = wx - 27 + t.offset[0] + meta[3] // 2, wy - 29 + t.offset[1] + meta[4] - 2
                    else:
                        root = self.game.world_position(x, y)
                    roots.append((t.obj, round(root[0]-x0), round(root[1]-y0)))
        self.terrain.blits(cover+banks,doreturn=False)
        for obj, x, y in roots:
            shade = relief.shadow(obj)
            self.terrain.blit(shade, (x - shade.get_width()//2, y - shade.get_height()//2))
        if heights:
            relief.mark_slopes(self.terrain, self.game, x0, y0)
        self.terrain_origin = x0, y0
        self.scaled_terrain = pg.transform.scale(self.terrain,
            (round(self.terrain.get_width() * self.zoom), round(self.terrain.get_height() * self.zoom)))

    def draw_traveller(self, sprites):
        """Queue the actor by foot depth. Props never change selection or picking."""
        g = self.game
        if g.state in ("rescue_depart","credits","intro"):
            return None
        px,py = g.world_position()
        depth = py+.1
        face = self.direction
        job = g.job
        moving = bool(g.route or self.walking)
        boat = g.boating
        clock = self.elapsed
        picture = None
        alpha = 1.
        if job and job.name in ("swim","ashore"):
            u = actor.ease(job.elapsed/job.duration,0,1)
            tx,ty = g.world_position(*job.target)
            face = 56 if tx<px else 57
            px,py = px+u*(tx-px),py+u*(ty-py)
            depth = py+.2
            picture = actor.swimming(clock,face==56,u if job.name=="swim" else 1-u)
        elif g.swimming:
            fishing = job and job.name=="scoop"
            reach = actor.pulse(timing.sweep(job,timing.sea_steps(g,job))[1],.38,.57,.73,.9) if job and job.name in ("scoop","inspect","search") else 0
            left = activities.facing_left(g,job) if job and not fishing else face==56 and not reach
            if fishing and job.duel:
                self.direction = 57
                left = False
            picture = actor.swimming(clock,left,1.,reach,job if fishing and job.duel else None)
        elif g.state=="crossing":
            scene = g.cinematic
            u = min(1,scene["elapsed"]/scene["duration"])
            start,end = scene["start"],scene["end"]
            px,py = g.world_position(*(a+(b-a)*u for a,b in zip(start,end)))
            py -= 3*math.sin(math.pi*u)
            depth = py+5
            face = 52 if project(*end)[0]>project(*start)[0] else 50
            boat,moving = False,True
            if scene["kind"]=="board":
                hull = pg.transform.scale_by(canoe.hull(g.canoe_heading),self.zoom)
                bx,by = self.to_screen(*project(*end))
                rect = hull.get_rect(center=(round(bx),round(by)))
                depth = max(depth,project(*end)[1]+1)
                sprites.append((project(*end)[1],hull,rect.topleft,None))
        elif g.state in ("sleep_enter","sleep_exit"):
            tree = g.tile(*g.position).obj==45
            u = min(1,g.state_time/(3.2 if tree else 1.5))
            entering = g.state=="sleep_enter"
            if not entering:
                u = 1-u
            depth = py+1
            if tree:
                lx,ly = g.world_position(*g.tree_root(*g.position))
                lx += 2
                approach = min(1,u*4)
                climb = max(0,(u-.25)/.75)
                face = 52 if (lx>px)==entering else 50
                px,py = px+(lx-px)*approach+3*climb,py+(ly-py)*approach-19*climb
                if climb:
                    picture = actor.travel(51,u*3.2,moving=True,climb=True)
                moving = True
                alpha = 1-actor.ease(u,.83,1.)
            else:
                face,moving = (51 if entering else 53),True
                px -= u*7
                py -= u*5
                alpha = 1-actor.ease(u,.48,.92)
        elif g.state=="dying":
            picture = actor.blank()
            activities.settle(picture,g.state_time/2.4,faint=True)
        elif g.state=="rescue_board":
            dest = g.rescue["dock"]
            face = 52 if dest[0]>=px else 50
            moving = True
            alpha = actor.ease(math.dist((px,py),dest),1,11)
            py -= (1-alpha)*10
        elif g.approaching_pickup():
            dx,dy = pg.Vector2(project(*job.aim))-project(g.x,g.y)
            self.direction = face = actor.heading(dx,dy)
            moving = True
        elif job:
            picture = activities.frame(g,job)
            face = 56 if activities.facing_left(g,job) else 57
            self.direction = face
            offset,step = activities.stance(g,job,face)
            if step is not None:
                picture = actor.travel(step,job.elapsed,moving=True)
            px += offset.x
            py += offset.y
            depth = py+.3
            if activities.by_tree(g,job) or job.name=="chop":
                depth = max(depth,g.world_position(*g.tree_root(*job.target))[1]+.3)
            elif job.name in ("gather","beacon"):
                depth = max(depth,py+activities.target_offset(g,job).y+.3)
        if picture is None:
            if boat:
                face = canoe.facing(g.canoe_heading)
            picture = actor.travel(face,clock,moving=moving,quiet=g.sneaking,boat=boat)
        sx,sy = self.to_screen(px,py)
        if hasattr(self,"light") and g.state in ("play","critical","rescue_walk"):
            self.light.traveller((sx,sy),not g.swimming and g.own(forage.LANTERN),moving,face,g.torch>0 and seasons.bloom(g))
        if boat:
            tick = int(clock*12)%6 if moving else -1
            hull = pg.transform.scale_by(canoe.hull(g.canoe_heading,tick),self.zoom)
            rect = hull.get_rect(center=(round(sx),round(sy)))
            sprites.append((py,hull,rect.topleft,None))
        image,pos = actor.project_cel(picture,self.zoom,(sx,sy))
        if alpha<1:
            image.set_alpha(round(255*alpha))
        bounds = pg.Rect(0,0,round(14*self.zoom*actor.WIDTH),round(27*self.zoom*actor.HEIGHT))
        bounds.midbottom = (round(sx),round(sy))
        # On a slope, the avatar in an adjacent cell can project in front
        # of a flame. Reveal the coals only while the two overlap.
        for fx,fy in getattr(self,"fire_centres",()):
            if depth>fy and bounds.collidepoint(self.to_screen(fx,fy-4)):
                image.set_alpha(round(140*alpha))
                break
        sprites.append((depth,image,pos,None))
        if job and job.name=="gather" and job.hit and job.elapsed<.91*job.duration:
            # Reuse the exact map pixels, dropping only the sparkle and shadow.
            pose,centre,scale = activities.pickup_pose(g,job)
            side = -1 if face==56 else 1
            cx,cy = self.to_screen(px+centre.x*side,py+centre.y+10*scale)
            item = forage.MOON if job.product==forage.HERB and job.variant==1 else job.product
            held = pg.transform.scale_by(keepsakes.pick_mask(item),self.zoom*scale)
            rect = held.get_rect(midbottom=(round(cx),round(cy)))
            hand = actor.on_island(pose.hand-actor.O)
            finger = self.to_screen(px+hand.x*side,py+hand.y)
            pg.draw.circle(held,"#ffd191",pg.Vector2(finger)-rect.topleft,max(1,round(self.zoom*.7)))
            sprites.append((depth+.01,held,rect.topleft,None))
        if job and job.name=="catch" and job.product in (forage.BUG_NET,forage.CRAB_NET):
            net,point = wildlife.swing(g,job,bounds,self.to_screen,self.zoom)
            sprites.append((depth+1,net,point,None))
        return bounds

    def draw_world(self):
        if not hasattr(self,"light"):
            self.light = dusk.Light()
        light = self.light
        light.begin(self)
        self.build_terrain()
        self.screen.fill(BG)
        self.screen.set_clip((0, 64, 960, 594))
        self.screen.blit(self.scaled_terrain, tuple(round(v) for v in self.to_screen(*self.terrain_origin)))
        scenery.glints(self.screen,self.glints,self.zoom,self.view_origin(),self.elapsed)
        scenery.surf(self.screen,self.waves,self.zoom,self.view_origin(),self.elapsed)
        season = self.game.season
        sprites = []
        self.fire_centres = []
        walk_only = self.walk_only()
        self.hitboxes = []
        self.animal_hits = []
        if self.game.state == "play":
            for home,a in self.game.animals.items():
                job = self.game.job
                opacity = a.opacity(self.game)
                if not opacity or (job and job.name=="catch" and job.target==home and job.hit):
                    continue
                x,y = self.game.world_position(a.x,a.y)
                pic,box = wildlife.picture(a.name,x,y,sum(home),self.elapsed,self.game.world_position(),
                                           self.zoom,self.view_origin(),a)
                if box.colliderect(self.screen.get_clip()):
                    if opacity<1:
                        pic.set_alpha(round(opacity*255))
                    sprites.append((y+.2,pic,box.topleft,(home,)))
        for y in range(60):
            for x in range(60):
                t = self.game.tile(x, y)
                if not self.visible_tile(x, y):
                    continue
                if self.game.state == "intro" and t.obj == 36 and self.game.state_time < 5:
                    continue
                wx, wy = project(x, y, t.height)
                sx, sy = self.to_screen(wx, wy)
                if not (-180 < sx < 1120 and -180 < sy < 820):
                    continue
                job = self.game.job if self.game.job and self.game.job.target==(x,y) else None
                if t.art in (1,LAKE):
                    if light.night and t.obj in (0,-1):
                        light.ripple(scenery.variation(self.game.seed,x,y),sx,sy)
                elif light.insects or season in (seasons.SPRING,seasons.AUTUMN):
                    light.habitat(self.game,x,y,(sx,sy))
                if job and (job.name=="chop" or activities.by_tree(self.game,job)):
                    root = self.game.world_position(*self.game.tree_root(x,y))
                    art,pivot = woodland.performance(self.game,job,self.elapsed,self.assets)
                    px,py = self.to_screen(root[0]-pivot.x,root[1]-pivot.y)
                    tile = (x,y) if job.name=="search" or t.obj in TIMBER else None
                    sprites.append((root[1],pg.transform.scale_by(art,self.zoom),(round(px),round(py)),tile))
                elif t.obj in FIREPITS and not t.unfinished:
                    art,glow = hearth.fire(t,self.elapsed,self.game.weather,job,signal=self.game.smoke_source==(x,y))
                    wx,wy = self.game.world_position(x,y)
                    if glow:
                        self.fire_centres.append((wx,wy))
                        size = .55+.09*fuel.stage(t)
                        size *= hearth.exposure(self.game.weather)
                        light.emitter("fire",self.to_screen(wx,wy-4),size+.025*math.sin(self.elapsed*9+x))
                        halo = pg.transform.scale_by(glow,self.zoom)
                        self.screen.blit(halo,halo.get_rect(center=self.to_screen(wx,wy)))
                    px,py = self.to_screen(wx-hearth.ROOT[0],wy-hearth.ROOT[1])
                    sprites.append((wy,pg.transform.scale_by(art,self.zoom),(round(px),round(py)),(x,y)))
                elif t.cache >= 0:
                    progress = job.elapsed/job.duration if job and job.name=="open" else 0
                    pic = shorelight.crate(t.cache%len(beacon.PARTS),self.elapsed,progress)
                    pos = round(sx-18*self.zoom),round(sy-32*self.zoom)
                    sprites.append((wy,pg.transform.scale_by(pic,self.zoom),pos,(x,y)))
                elif self.game.lamp_site==(x,y) or (job and job.name=="beacon" and job.elapsed):
                    wx,wy = self.game.world_position(*self.game.find_root((x,y),-1))
                    progress = 1 if self.game.lamp_site else job.elapsed/job.duration
                    if progress>=.81:
                        light.emitter("lamp",self.to_screen(wx,wy-17))
                        aura = shorelight.halo(round(4+2*math.sin(self.elapsed*4)))
                        glow = pg.transform.scale_by(aura,self.zoom)
                        self.screen.blit(glow,glow.get_rect(center=self.to_screen(wx,wy-17)))
                    pic = shorelight.lantern(self.elapsed,progress)
                    px,py = self.to_screen(wx-14,wy-29)
                    sprites.append((wy-.2,pg.transform.scale_by(pic,self.zoom),(round(px),round(py)),(x,y)))
                elif (item := self.game.find_at((x,y))) is not None:
                    wx,wy = self.game.world_position(*self.game.find_root((x,y),item))
                    n = scenery.variation(self.game.seed,x,y)
                    phase = self.elapsed+n*.13
                    pic = keepsakes.ground(item,phase)
                    if item==forage.HERB and seasons.bloom(self.game) and botany.stage(self.game,(x,y))==2:
                        pic = keepsakes.ground(forage.MOON,phase)
                        light.emitter("bloom",self.to_screen(wx,wy-10),1+.08*math.sin(phase*2))
                    if item in forage.PLANTS:
                        pic = botany.portrait(pic,botany.stage(self.game,(x,y)))
                    image = pg.transform.scale_by(pic,self.zoom)
                    px,py = self.to_screen(wx,wy)
                    box = image.get_rect(midbottom=(round(px),round(py+3*self.zoom)))
                    sprites.append((wy-.2,image,box.topleft,(x,y)))
                elif (x,y) in self.game.roots and t.obj==-1:
                    root = self.game.roots[x,y]
                    art = woodland.shoot(root.name,int(root.age*4),season)
                    wx,wy = self.game.world_position(*self.game.tree_root(x,y))
                    px,py = self.to_screen(wx-20,wy-43)
                    sprites.append((wy,pg.transform.scale_by(art,self.zoom),(round(px),round(py)),(x,y)))
                elif t.obj in TIMBER:
                    wx, wy = self.game.world_position(*self.game.tree_root(x,y))
                    n = scenery.variation(self.game.seed,x,y)
                    name = habitats.tree_name(self.game,x,y)
                    tree = flora.tree(name,n%6,int(self.elapsed*2+n*.37)%4,season)
                    tree = woodland.laden(tree,ecology.stock(self.game,(x,y)))
                    image = pg.transform.scale_by(botany.portrait(tree,botany.stage(self.game,(x,y))),self.zoom)
                    px, py = self.to_screen(wx-20,wy-43)
                    sprites.append((wy,image,(round(px),round(py)),(x,y)))
                elif 1 <= t.obj <= 18 and t.offset is None:
                    joins = scenery.connections(self.game,x,y) if not t.kind else 0
                    flow = waters.flow(self.game)
                    water = scenery.stream(t.obj,t.reverse,int(self.elapsed*(8+flow))%8,joins,scenery.river_keys(self.game,x,y),flow)
                    image = pg.transform.scale_by(water,self.zoom)
                    px, py = self.to_screen(wx-28,wy-30)
                    sprites.append((wy-64,image,(round(px),round(py)),(x,y)))
                elif t.obj==40 and t.art==1 and not t.unfinished:
                    image = pg.transform.scale_by(canoe.hull(int(t.phase)%360),self.zoom)
                    sprites.append((wy,image,image.get_rect(center=(round(sx),round(sy))).topleft,(x,y)))
                elif t.obj > 0:
                    meta = DATA["sprites"][t.obj]
                    frame = int(t.phase)
                    if 1 <= t.obj <= 24:
                        # A common clock keeps adjoining segments in sync.
                        frame = int(self.elapsed * max(1, meta[6]))
                    elif t.obj <= 28 or t.obj in (36, 37):
                        frame = int(self.elapsed * max(1, meta[6]) + (x * 7 + y * 13) * .37)
                    if t.reverse and t.obj <= 24:
                        frame = max(1, meta[5]) - 1 - frame % max(1, meta[5])
                    if t.obj in (29, 38) and not t.unfinished:
                        frame = max(0, meta[5] - 1) if t.crop <= 0 else int(t.obj==29 and t.crop<42)
                        if t.fallow or botany.stage(self.game,(x,y)) in (0,1,4) or job and job.name in ('eat','pick','harvest') and job.elapsed/job.duration>=.38:
                            frame = 0
                    if t.unfinished:
                        stages = (6, 3, 4, 3, 6, 4, 5, 5, 2)[t.obj - 38]
                        stage = min(stages - 1, max(0, int((BUILD_WORK - t.work) * stages / BUILD_WORK)))
                        sprite = self.assets.sprite(t.obj, meta[5] + stage, construction=True)
                    else:
                        sprite = self.assets.sprite(t.obj, frame)
                    if t.obj==36 and t.reverse and sprite:
                        sprite = pg.transform.flip(sprite,True,False)
                    if sprite:
                        ox, oy = t.offset or meta[7:9]
                        if t.obj in TRUNKS:
                            wx, wy = self.game.world_position(*self.game.tree_root(x, y))
                            # The platform and roof extend to the right of the trunk.
                            ox, oy = 27 - (meta[3] / 2 if t.obj in TIMBER else 13), 31 - meta[4]
                        elif t.obj == 29:
                            wx, wy = self.game.bush_root(x,y)
                            ox, oy = 27 - meta[3] / 2, 34 - meta[4]
                        px, py = self.to_screen(wx - 27 + ox, wy - 29 + oy)
                        if t.obj in (29,34,39,43,44,45):
                            sprite = flora.foliage(sprite,season)
                        if t.obj==34:
                            sprite = woodland.laden(sprite,ecology.stock(self.game,(x,y)))
                        if t.obj in (29,34,38) and not t.unfinished:
                            sprite = botany.portrait(sprite,botany.stage(self.game,(x,y)))
                        if t.obj in (39,45) and not t.unfinished and light.night>.12:
                            sprite = dusk.window(sprite,t.obj,True)
                            u,v = (5,14) if t.obj==39 else (25,20)
                            light.emitter("door",(px+u*self.zoom,py+v*self.zoom))
                        if job and job.name=="eat" and t.obj==29:
                            u = job.elapsed/job.duration
                            pull = actor.pulse(u,.269,.36,.377,.45)
                            px += (1 if activities.facing_left(self.game,job) else -1)*self.zoom*pull*1.7
                            py += self.zoom*pull
                        image = pg.transform.scale(sprite, (round(sprite.get_width()*self.zoom),
                                                              round(sprite.get_height()*self.zoom)))
                        sprites.append((wy, image, (round(px), round(py)), (x, y)))
        waters.draw_fish(self)
        actor_rect = self.draw_traveller(sprites)
        for depth, image, position, tile in sorted(sprites, key=lambda item: item[0]):
            if tile and len(tile)==1:
                self.screen.blit(image,position)
                if self.game.animals[tile[0]].opacity(self.game)>.25:
                    self.animal_hits.append((image.get_rect(topleft=position),tile[0],image,len(self.hitboxes)))
                continue
            rect = image.get_rect(topleft=position)
            # Fade only the crown, preserving the colour key for picking.
            if tile and self.game.tile(*tile).obj in TRUNKS and not (
                    self.game.job and self.game.job.target==tile and self.game.job.name in ('chop','search','pick')):
                if walk_only:
                    image.set_alpha(64)
                elif (actor_rect and depth > self.game.world_position()[1] and
                      rect.collidepoint(actor_rect.centerx, actor_rect.centery)):
                    image.set_alpha(108)
            self.screen.blit(image, position)
            if tile:
                if (item := self.game.find_at(tile)):
                    # The shadow and sparkle belong to the picture only.
                    phase = botany.stage(self.game,tile)
                    if item==forage.HERB and seasons.bloom(self.game) and phase==2:
                        item = forage.MOON
                    mask = keepsakes.pick_mask(item)
                    if item in forage.PLANTS:
                        mask = botany.portrait(mask,phase)
                    image = pg.transform.scale(mask,rect.size)
                # A crate's cast shadow and the sparkle are not action targets.
                if self.game.tile(*tile).cache>=0:
                    image = pg.transform.scale(shorelight.box_mask(),rect.size)
                self.hitboxes.append((rect, tile, image))
        light.finish(self)
        if (self.selected and self.game.state=="play" and self.game.tile(*self.selected).seen
                and not rhythm.active(self.game) and not (self.game.job and self.game.job.name=="watch")):
            points=[self.to_screen(*p) for p in self.game.polygon(*self.selected)]
            pg.draw.polygon(self.screen, relief.INK, points, 2)
            pg.draw.polygon(self.screen, (255,235,169), points, 1)
        if self.game.state == "play":
            for n, p in enumerate(self.game.known_route()):
                queued = self.game.queued
                if queued and queued.name in ("gather","beacon") and n==len(self.game.route)-1:
                    p = queued.aim
                point = tuple(round(v) for v in self.to_screen(*self.game.world_position(*p)))
                pg.draw.circle(self.screen, (47, 69, 53), point, 3)
                pg.draw.circle(self.screen, (255, 231, 165), point, 2 if n < len(self.game.route) - 1 else 3)
        if self.game.state == "play" and hasattr(self, "window"):
            target = self.inspected_tile()
            if rhythm.active(self.game) or self.game.job and self.game.job.name=="watch":
                target = None
            else:
                self.preview_walk(target)
            if target and (target != self.selected or self.game.plant) and self.game.tile(*target).seen:
                corners = [self.to_screen(*p) for p in self.game.polygon(*target)]
                marker = relief.CREAM
                if self.game.plant and not (self.game.boating or self.game.swimming):
                    marker = (218,112,87) if garden.problem(self.game,target) else (156,233,151) if garden.rating(self.game,target)[0]>=55 else GOLD
                for i, vertex in enumerate(corners):
                    for neighbor in (corners[i-1], corners[(i+1)%4]):
                        tip = relief.blend(vertex, neighbor, .24)
                        pg.draw.line(self.screen, relief.INK, vertex, tip, 3)
                        pg.draw.line(self.screen, marker, vertex, tip, 1)
        if self.game.state == "intro":
            from .cinematics import intro_frame
            scene = intro_frame(self.game)
            if scene["ship"]:
                sailboat.draw(self,scene["ship"],scene["heading"],self.game.state_time,scene["pose"]==101)
            if scene["actor"]:
                swimmer = actor.swimming(self.game.state_time,scene["flip"])
                ax,ay = self.to_screen(*scene["actor"])
                self.screen.blit(*actor.project_cel(swimmer,self.zoom,(ax,ay)))
        if self.game.state.startswith("rescue"):
            sailboat.draw_launch(self)
        self.screen.set_clip(None)

    def nearby_target(self, action):
        predicates = {
            "drink": self.game.freshwater,
            "fill": self.game.freshwater,
            "eat": lambda t: t.obj in (29, 38) and t.crop <= 0 and not t.unfinished,
            "chop": lambda t: t.obj in TIMBER,
            "hunt": lambda t: t.obj in TREES,
        }
        predicate = predicates.get(action)
        selected = self.game.tile(*self.selected)
        if predicate is None or predicate(selected) or action == "chop" and selected.obj == 34:
            return self.selected
        cx, cy = self.game.position
        candidates = [(x, y) for x in range(max(0, cx - 3), min(60, cx + 4))
                      for y in range(max(0, cy - 3), min(60, cy + 4))
                      if self.game.tile(x, y).seen and predicate(self.game.tile(x, y))]
        return min(candidates, key=lambda p: math.dist(p, self.game.position)) if candidates else self.selected

    def command(self, action, product=-1):
        if action in ("ashore","scoop"):
            return self.game.request(action)
        target = self.nearby_target(action)
        if action == "drink" and product == 180:
            target = self.game.position
        if action == "use":
            target = self.game.position
        if action=="search" and self.game.boating and self.game.tile(*target).obj not in (36,37):
            p,_,keys,_ = quickbar.focus(self)
            if "salvage" in keys:
                return self.interact()
        if action=="swim" and not waters.open_water(self.game.tile(*target)):
            if not any(waters.open_water(self.game.tile(*n)) for n in self.game.neighbors(*target)):
                target = self.game.position
        if self.game.request(action, target, product) and action not in ("craft", "rest", "bandage","use") and product != 180:
            self.selected = target
            if action=="plant":
                self.game.notice_time = 0

    def recipe_list(self):
        return [i for i in RECIPES if (i in forage.RECIPES) == self.handwork]

    def recipe_group(self,handwork):
        self.handwork, self.scroll = handwork, 0
        self.buttons.clear()

    def scroll_limit(self):
        if self.tab == "建造":
            return max(0, 85 * (len(BUILDINGS) - 4))
        if self.tab == "制作":
            return max(0, 80 * (len(self.recipe_list()) - 4))
        if self.tab == "背包":
            return max(0, (sum(n > 0 for n in self.game.inventory.values()) - 10) * 32)
        return 0

    def objective(self):
        game = self.game
        if timing.sea_steps(game,game.job):
            return "正在打捞遗物" if game.job.name=="search" and game.tile(*game.job.target).obj in (36,37) else "正在搜寻物资"
        if game.job and game.job.name=="watch":
            return "正在辨认暗礁……"
        if not game.own(C["ROHAXT"]) and not (game.boating or game.swimming or game.own(C["ROHFERNROHR"])):
            return "搜索树枝和石头，制作石斧"
        if not game.own(C["ROHFERNROHR"]):
            if game.boating or game.swimming==1:
                p,_,_,_ = quickbar.focus(self)
                if game.tile(*p).obj==37:
                    return "这是另一艘沉船，望远镜在别处" if game.own(C["ROHKARTE"]) else "此处有藏宝图，按 E 打捞"
                return "靠近沉船，按 E 打捞望远镜"
            if any(t.seen and t.obj == 40 and not t.unfinished for col in game.tiles for t in col):
                return "登上独木舟，打捞沉船"
            return "砍树取原木，在海岸造独木舟"
        if (game.swimming or game.boating) and not game.surveyed and not rescue.has_chart(game):
            nearby = encounters.nearby_wreck(game)
            if nearby and game.tile(*nearby).obj==37:
                return "按 E 打捞藏宝图"
            return "打捞另一艘沉船或靠岸找交班簿"
        if game.swimming:
            return '已找到望远镜，游回岸边'
        if game.boating:
            return '选择空旷的海岸，按 E 靠岸'
        return rescue.objective(game)

    def draw_mini(self, full=False):
        chart.draw(self, full)

    def toggle_contours(self):
        self.contours = not self.contours
        self.buttons.clear()

    def draw_chart(self):
        chart.overview(self)

    def recenter(self):
        self.camera = list(self.focus_position())
        self.map_open = self.dragging = False
        self.buttons.clear()

    def describe_tile(self, t):
        if t.unfinished:
            return BUILDINGS[t.obj] + " · 施工中"
        if t.cache >= 0:
            return "漂流补给箱"
        if t.obj in (36, 37):
            item = encounters.cargo(t.obj)
            return "沉船 · "+("已打捞"+NAMES[item] if self.game.own(item) else "可打捞"+NAMES[item] if self.game.boating or self.game.swimming else "乘船或游泳靠近")
        if t.obj in (29, 38):
            crop = "浆果丛" if t.obj == 29 else "农田"
            if t.fallow:
                return "农田 · 待播种"
            if t.obj == 38 and t.art != 4 and t.crop > 0:
                return "农田 · 缺水，生长暂停"
            rate = seasons.growth(self.game.season,self.game.weather,t.obj)
            return crop + (" · 已成熟" if t.crop <= 0 else f" · 约 {math.ceil(t.crop / rate)} 秒成熟")
        if self.game.freshwater(t):
            if t.art == LAKE:
                return "湖泊 · 岸边可取淡水"
            if t.obj in (3,4) and t.offset is None:
                return "瀑布 · 淡水"
            if t.obj == 41:
                return "水管 · 已通水"
            if 15 <= t.obj <= 18:
                return "山泉 · 淡水"
            if 11 <= t.obj <= 14:
                return "入海口 · 淡水"
            return "山溪 · 淡水" if t.kind else "溪流 · 淡水"
        if t.obj in BUILDINGS:
            return BUILDINGS[t.obj] + (" · 未通水" if t.obj == 41 else "")
        if t.obj == 35:
            return f"篝火 · {t.fire_id}"
        if t.obj in TREES:
            return "大树 · 可搭树屋" if t.obj == 34 else "树木 · 可在树下搜索"
        return "海面" if t.art == 1 else "沙滩" if t.art == 2 else "坡地" if t.kind else "湿润的空地" if t.art == 4 else "空地"

    def draw_panel(self):
        if self.game.state.startswith("rescue"):
            return voyage.homeward(self)
        pg.draw.rect(self.screen, (17, 31, 35), (960, 64, 320, 656))
        pg.draw.rect(self.screen, (15, 30, 33), (0, 0, 1280, 64))
        self.text("余岸", 24, 14, 27, GOLD)
        for i, (label, value) in enumerate((("水分", self.game.water), ("饱食", self.game.food), ("生命", self.game.health))):
            x = 260 + i * 140
            self.text(f"{label}   {int(value)}", x, 13, 14)
            pg.draw.rect(self.screen, CARD, (x, 43, 115, 4))
            tint = (223, 118, 92) if value <= 25 else (220, 180, 108) if value < 45 else (120, 169, 151)
            pg.draw.rect(self.screen, tint, (x, 43, 115 * value / 100, 4))
        self.draw_clock()
        self.button("菜单 Esc", (1145, 12, 115, 40), lambda: setattr(self, "menu", "pause"))
        self.button("地图 M", (142, 12, 100, 40), self.toggle_map)
        if self.game.state == "play":
            relief.peak_icon(self.screen,882,24,GOLD)
            self.text(f"海拔 {relief.metres(self.game.elevation())} 米",916,20,16,TEXT)
            self.button("等高线 H", (1015, 12, 112, 40), self.toggle_contours, active=self.contours)
        self.draw_mini()
        if self.game.state=='play':
            self.buttons.append((pg.Rect(970,67,302,29),self.call_rescue,True))
        self.text(f"救援信号  {int(self.game.signal / 3600)}%  ›", 980, 74, 14, GOLD)
        pg.draw.rect(self.screen, CARD, (1102, 83, 155, 4))
        pg.draw.rect(self.screen, GOLD, (1102, 83, int(155 * self.game.signal / 360000), 4))
        fires = sorted([t for col in self.game.tiles for t in col if t.seen and t.obj == 35], key=lambda t: t.fire_id)
        show_fuel = pg.Rect(972, 95, 304, 52).collidepoint(self.pointer())
        self.text(self.objective(), 980, 99, 14, TEXT)
        if self.game.smoke and not show_fuel:
            self.text(f"前灯白烟  {math.ceil(self.game.smoke)} 秒   ·   移来查看火势",980,123,13,GOLD)
        elif fires and (show_fuel or self.game.weather):
            self.fire_scroll = min(self.fire_scroll,max(0,len(fires)-2))
            names = ("小暖团", "橘子糖", "星星豆", "栗子球", "小太阳", "暖呼呼", "萤火糖", "小火苗", "糯米团", "红豆包", "晚安灯", "棉花糖")
            weather = ('风雪' if self.game.season==seasons.WINTER else '风雨')+'减弱火光' if self.game.weather else ''
            status = []
            for t in fires[self.fire_scroll:self.fire_scroll+2]:
                seconds = math.ceil(t.fuel / self.game.fire_rate(t))
                name = names[(t.fire_id - 1) * 7 % len(names)] if len(fires)==1 else ""
                status.append(f"{name}#{t.fire_id}  {seconds//60}:{seconds%60:02}")
            if weather:
                status.append(weather)
            if len(fires)>2:
                status.append(f"滚轮 {self.fire_scroll+1}/{len(fires)}")
            self.text("    ".join(status),980,123,13,MUTED)
        elif fires:
            self.text(f"篝火 {len(fires)}  · 移来查看剩余时间", 980, 123, 13, MUTED)
        for i, tab in enumerate(("行动", "建造", "背包", "制作","手记")):
            self.button(tab, (975 + i * 59, 153, 56, 42), lambda t=tab: self.set_tab(t), active=tab == self.tab)
        if len(self.game.lamp_parts)>getattr(self,"read_parts",0) and self.tab!="手记":
            pg.draw.circle(self.screen,GOLD,(1259,161),4)
        self.screen.set_clip((972, 202, 306, 365))
        limit = self.scroll_limit()
        self.scroll = min(self.scroll, limit)
        if limit:
            pg.draw.rect(self.screen, CARD, (1269, 206, 3, 353))
            thumb = int(353 * 353 / (limit + 353))
            pg.draw.rect(self.screen, (119, 161, 147), (1269, 206 + (353 - thumb) * self.scroll // limit, 3, thumb))
        y = 208 - self.scroll
        t = self.game.tile(*self.selected)
        found = self.game.find_at(self.selected)
        if self.game.job and self.game.job.name=="chop" and self.game.job.target==self.selected:
            found = near = None
        else:
            near = self.nearby_find()
        if self.tab=="行动" and self.game.boating:
            quickbar.boat_panel(self,y)
        elif self.tab=="行动" and self.game.swimming:
            g = self.game
            sea = g.swimming==waters.SEA
            self.text("外海 · 浪急" if sea else "湖中 · 水静",982,y+6,21,GOLD)
            self.text(f"体力  {math.ceil(g.stamina)} / 100",982,y+50,16,TEXT)
            pg.draw.rect(self.screen,CARD,(982,y+81,274,6))
            pg.draw.rect(self.screen,(242,150,99) if g.stamina<35 else (102,197,177),(982,y+81,2.74*g.stamina,6))
            tracking = fishtrack.active(g.job)
            catching = handfish.active(g.job)
            self.text("白线留在金色区里，满格自动合掌。" if tracking else "跟丢了也会保留这一轮的进度。" if catching else "海浪耗力是湖中的 3.5 倍" if sea else "看准鱼影，游近后再出手。",982,y+103,15,MUTED)
            self.button("按住向右，松开向左" if tracking else "合掌   空格 / F" if catching else "徒手捞鱼  F",(980,y+151,279,44),
                        lambda:self.hold_gauge() if tracking else rhythm.tap(g) if catching else g.request("scoop"),
                        not g.returning and (tracking or catching or not waters.busy(g)))
            self.button("游回岸边" if not g.returning else "正在返岸",(980,y+206,279,44),lambda:g.request("ashore"),not g.returning)
            old = g.job and g.job.name=="scoop" and not catching
            self.text("按住空格围鱼，鱼猛冲时松手。" if old and not tracking else "鼠标或左右键跟鱼，亮起后点一下。" if catching else "空格或鼠标左键控制白线跟鱼。",982,y+274,15,TEXT)
            self.text("体力不足或夜深时会自动返岸。",982,y+304,15,MUTED)
        elif self.tab == "行动":
            actions = ["search", "eat", "drink", "rest", "chop", "fish", "hunt", "light", "dig"]
            for i, action in enumerate(actions):
                wait = ecology.wait_label(self.game,self.selected) if action=="search" else ""
                label = quickbar.tree_label(self.game,self.selected) if action=="search" and t.obj in TREES else LABELS[action]
                self.button(wait or label,(980+(i%2)*145,y+(i//2)*54,136,44),lambda a=action:self.command(a),not wait)
            self.button("下水游泳" if self.game.stamina>=35 else f"恢复体力 {int(self.game.stamina)}/35",
                        (1125,y+216,136,44),lambda:self.command("swim"),not self.game.boating and self.game.stamina>=35)
            shovel = self.game.own(C["ROHSCHAUFEL"])
            label = "回应船灯  R" if self.game.signal>=rescue.HAIL else "救援主线  R"
            self.button(label,(980,y+282,136 if shovel else 280,44),self.call_rescue,active=self.game.signal>=rescue.HAIL)
            if shovel:
                self.button("结束选株" if getattr(self,"transplant",False) else "移栽选株",(1125,y+282,136,44),self.toggle_garden,
                            not self.game.boating,active=getattr(self,"transplant",False))
            if shovel and getattr(self,"transplant",False):
                self.text("点选植株，再点左下角「带土挖出」" if not self.game.plant else "指向空地看成活率，点地后再点「种下」",984,539,13,GOLD)
            elif seasons.bloom(self.game) and not (self.game.torch or self.game.own(forage.LANTERN)):
                self.text("野外手工 · 树枝和松脂可做火把",984,539,13,GOLD)
            else:
                self.text("E 拾取   ·   Shift 轻步靠近   ·   F 捕捉",984,539,13,MUTED)
        elif self.tab == "建造":
            first = self.scroll // 85
            y = 208
            for item, name in list(BUILDINGS.items())[first:first + 4]:
                resume = t.unfinished and t.obj == item
                costs = t.remaining if resume else {i: n for i, n in enumerate(DATA["sprites"][item][9]) if n}
                self.button(("继续建造 · " if resume else "") + name, (980, y, 280, 42),
                            lambda p=item: self.command("build", p), active=resume, icon=item)
                message = "  ".join(f"{NAMES[i]} {self.game.inventory.get(i, 0)}/{n}" for i, n in costs.items())
                self.text(message or ("材料已备齐" if resume else "需要石锄和湿润的平地"), 988, y + 45, 13, MUTED, 270)
                if item == 46:
                    self.text(rescue.spacing(self.game,self.selected),988,y+63,13,GOLD)
                y += 85
        elif self.tab == "手记":
            self.draw_notes()
        elif self.tab == "制作":
            self.button("工具与补给",(980,205,132,34),lambda:self.recipe_group(False),active=not self.handwork)
            self.button("野外手工",(1118,205,142,34),lambda:self.recipe_group(True),active=self.handwork)
            first = self.scroll // 80
            y = 245
            for item in self.recipe_list()[first:first + 4]:
                costs, prerequisite = self.game.ingredients(item),RECIPES[item][1]
                owned = self.game.craft_full(item)
                suffix = ("已满" if item == 181 else "已有") if owned else "需" + NAMES[prerequisite] if prerequisite and not self.game.own(prerequisite) else ""
                if item in forage.STACK and self.game.own(item):
                    suffix = f"背包 ×{self.game.inventory[item]}"
                self.button(NAMES[item], (980, y, 280, 34), lambda p=item: self.command("craft", p),
                            not owned, icon=item if item not in (180,181) else None)
                if suffix:
                    self.text(suffix, 1119, y + 7, 13, MUTED)
                self.text(f"{craft_seconds(item):g} 秒", 1200, y + 7, 13, MUTED)
                message = "  ".join(f"{NAMES[i]} {self.game.inventory.get(i, 0)}/{n}" for i, n in costs.items())
                self.text(message, 989, y + 35, 13, MUTED, 267)
                if item in forage.USES:
                    self.text(forage.USES[item],989,y+54,13,GOLD)
                y += 80
        else:
            for item, count in sorted(self.game.inventory.items()):
                if count:
                    if item in forage.NAMES and item not in MATERIALS:
                        keepsakes.draw_icon(self.screen,item,1001,y+11)
                    elif 143 <= item <= 156 and (icon := self.assets.sprite(item)):
                        self.screen.blit(pg.transform.scale_by(icon, 1.4), (987, y + 1))
                    self.text(NAMES.get(item, '物品'), 1022, y, 16)
                    self.text(f"×{count}", 1120, y, 15, GOLD)
                    if item in forage.USABLE:
                        self.button(forage.USABLE[item],(1182,y-2,78,28),lambda i=item:self.command("use",i))
                    elif item==forage.MOON:
                        self.text("制月露灯",1188,y,14,MUTED)
                    elif item in forage.SOURCES and item >= 190:
                        self.text(forage.SOURCES[item],1194,y,14,MUTED)
                    elif item==forage.SILVER:
                        self.text('烤两份',1194,y,14,GOLD)
                    elif item in (forage.BRINE,forage.SALT,forage.PEARL,forage.HARDWOOD,forage.DRY,forage.DEADWOOD):
                        self.text({forage.BRINE:'熬盐',forage.SALT:'腌鱼',forage.PEARL:'珍藏'}.get(item,'燃料'),1194,y,14,GOLD)
                    elif item in forage.RECIPES:
                        self.text("添柴用" if item==forage.KINDLING else "已装备",1194,y,14,MUTED)
                    elif item in forage.STORY:
                        self.text("见手记",1194,y,14,MUTED)
                    elif item in (forage.CRAB,forage.FISH):
                        self.text("篝火烤制",1194,y,14,MUTED)
                    y += 32
            bottle = f"水壶 {self.game.stored_water}/3" if self.game.waterskin else "还没有水壶"
            self.text(f"{bottle}    绷带 {self.game.bandages}/3", 987, y + 4, 15, GOLD)
        self.screen.set_clip(None)
        if fishtrack.active(self.game.job):
            self.text("跟鱼技巧",980,576,15,GOLD)
            self.text("白线有惯性，轻点能微调。",980,600,14,TEXT)
            self.text("偏得越远、越久，进度掉得越快。",980,624,13,MUTED)
        elif t.unfinished:
            self.text("选中  " + self.describe_tile(t), 980, 576, 15, GOLD)
            self.text(self.game.shortage(t.remaining) or "材料已备齐，可以继续施工。", 980, 604, 14, TEXT, 278)
            if self.game.state == "play":
                self.draw_elevation(compact=True)
        else:
            info = NAMES[found]+(" · 可收回" if found==forage.MARK else " · 可拾取") if found else self.describe_tile(t)
            if found==forage.HERB:
                info = "药草 · 可同时采月露花" if seasons.bloom(self.game) else "药草 · 日落后会开月露花"
            if self.selected in self.game.roots and not found:
                root = self.game.roots[self.selected]
                info = f"{root.name} · {'树桩' if root.age<.25 else '幼树'}  {int(root.age*100)}%"
            if self.selected in self.game.flowers and t.obj==-1 and not found:
                info = "野花 · 用木铲可带土移栽"
            if getattr(self,"transplant",False) and not self.game.plant and not self.game.swimming:
                spec = garden.source(self.game,self.selected)
                if spec:
                    info = spec.name+" · 可带土挖出"
                elif t.obj in TREES:
                    info = "移树 · 先砍伐再挖树根"
            if self.game.plant and not self.game.swimming:
                info = "手持 "+self.game.plant.name+" · 选择空地移栽"
            if self.game.swimming:
                info = '跟鱼 · A / D 移动，F 合掌' if handfish.active(self.game.job) else '游泳 · E 打捞或返岸，F 捞鱼'
            if botany.kind(self.game,self.selected) is not None and not self.game.plant:
                stage = botany.stage(self.game,self.selected)
                if stage!=2 or t.obj not in (29,38):
                    info = info.split(" · ")[0]+" · "+botany.PHASES[stage]
            if self.selected==self.game.lamp_site and not self.game.swimming:
                info = "岸灯 · 救援信号积累加快 25%"
            if self.game.boating and self.tab=='行动':
                actual = getattr(self,'focus_object',None)
                if actual and actual!=self.selected:
                    info = self.describe_tile(self.game.tile(*actual))
            label = '目标  ' if self.game.boating else '选中  '
            self.text(label + info if self.game.state != 'intro' else '海上漂流', 980, 576, 15, GOLD)
            if self.game.state == "play":
                self.draw_elevation()
            else:
                self.text("WASD 移动    E 互动    空格回到人物\n右键拖动视角    滚轮缩放", 980, 599, 13, MUTED, 280)
        self.button(f"喝水 K · {self.game.stored_water}/3", (980, 652, 136, 44), lambda: self.command("drink", 180), self.game.stored_water > 0 and not self.game.swimming)
        self.button(f"绷带 J · {self.game.bandages}", (1125, 652, 136, 44), lambda: self.command("bandage"), self.game.bandages > 0 and not self.game.swimming)
        pg.draw.rect(self.screen, (17, 31, 35), (0, 658, 960, 62))
        self.action_hint = ""
        entries = quickbar.draw(self,LABELS)
        if self.game.swimming:
            self.text(f"体力 {math.ceil(self.game.stamina)}  ·  " + ("正在返岸" if self.game.returning else "空格跟鱼" if fishtrack.active(self.game.job) else "F 合掌" if handfish.active(self.game.job) else "F 捞鱼"),797,701,12,GOLD)
        if self.game.torch and not self.game.own(forage.LANTERN):
            self.text(f"火把 {math.ceil(self.game.torch)} 秒",820,701,12,GOLD)
        if self.game.state=="play" and not entries and self.game.route:
            relief.draw_profile(self)
        if self.action_hint and not rhythm.active(self.game):
            size = self.assets.font(15).size(self.action_hint)[0]+30
            x = max(12,min(945-size,self.pointer()[0]-size//2))
            pg.draw.rect(self.screen,CARD,(x,614,size,34),border_radius=5)
            self.text(self.action_hint,x+15,620,15,GOLD)
        elif self.game.job and self.game.job.name=="watch":
            voyage.sightline(self)
        elif rhythm.active(self.game):
            rhythm.draw(self)
        elif (steps := timing.sea_steps(self.game,self.game.job)) and self.game.job.duration>=2*timing.SEA_SWEEP:
            i,_,n = timing.sweep(self.game.job,steps)
            pg.draw.rect(self.screen,CARD,(390,602,180,34),border_radius=6)
            self.text(steps[i],405,608,15,TEXT)
            self.text(f"{i+1} / {n}",509,608,15,GOLD)
        elif self.game.notice_time and not self.fuel_order:
            width = min(910, self.assets.font(16).size(self.game.notice)[0] + 32)
            height = 18+max(1,math.ceil(self.assets.font(16).size(self.game.notice)[0]/868))*self.assets.font(16).get_linesize()
            pg.draw.rect(self.screen, (18, 39, 40), (18, 642 - height, width, height), border_radius=5)
            pg.draw.rect(self.screen, GOLD, (18, 648 - height, 3, height - 12))
            self.text(self.game.notice, 32, 650 - height, 16, GOLD, 880)
        pointer = self.pointer()
        if (not rhythm.active(self.game) and 0 <= pointer[0] < 960 and 64 <= pointer[1] < 658 and not self.walk_only() and not (self.game.boating or self.game.swimming)
                and not chart.location(pointer,False) and self.game.state == "play"):
            hovered = self.object_at(pointer)
            home = self.animal_at(pointer)
            label = None
            if home:
                a = self.game.animals[home]
                net = critters.NET[a.name]
                method = NAMES[net] if self.game.own(net) else "徒手"
                hint = method+(" · 歇脚中" if a.resting() else " · 逃跑中" if a.burst else " · Shift 轻步")
                label = a.name+"  ·  "+hint
            elif hovered and botany.kind(self.game,hovered) is not None:
                phase = botany.stage(self.game,hovered)
                tile = self.game.tile(*hovered)
                label = ecology.species(self.game,hovered) if tile.obj in TREES else (
                    "农田" if tile.obj==38 else "浆果丛" if tile.obj==29 else NAMES.get(self.game.find_at(hovered),"野花"))
                label += " · "+botany.PHASES[phase]
                if self.game.find_at(hovered)==forage.HERB and seasons.bloom(self.game) and phase==2:
                    label += " · 月露花"
            elif hovered and (item := self.game.find_at(hovered)):
                label = "收回路标" if item == forage.MARK else "拾取 " + NAMES[item]
                if item==forage.HERB:
                    label = "采药草和月露花" if seasons.bloom(self.game) else "药草 · 日落开花"
            if getattr(self,"transplant",False) and hovered and (spec := garden.source(self.game,hovered)):
                label = "选择移栽 · "+spec.name
            if label:
                width = self.assets.font(14).size(label)[0]+18
                u,v = min(956-width,pointer[0]+16),min(625,pointer[1]+9)
                pg.draw.rect(self.screen,CARD,(u,v,width,27),border_radius=4)
                self.text(label,u+9,v+3,14,GOLD)
        target = self.inspected_tile()
        if (target and not rhythm.active(self.game) and self.game.state=="play" and self.game.tile(*target).seen and self.game.tile(*target).cache >= 0
                and not self.walk_only() and not self.game.boating):
            x, y = min(820, pointer[0] + 14), min(630, pointer[1] + 3)
            pg.draw.rect(self.screen, CARD, (x, y, 126, 23), border_radius=3)
            hint = "木石锤敲开  E" if self.game.own(C["ROHHAMMER"]) else "需要木石锤敲开"
            self.text(hint, x + 6, y + 3, 13, GOLD)

        if self.game.spark>0 and self.game.state=="play":
            quickbar.reward(self)
        quickbar.picker(self)

    def toggle_garden(self):
        self.transplant = not self.transplant
        if self.transplant:
            self.game.notify("选择植物后点「带土挖出」。移树要先砍伐，收好木料再挖树根。")
        else:
            self.game.notify("已恢复点击采集和进食。手里的植株仍然保留。" if self.game.plant else "已恢复点击采集和进食。")

    def set_tab(self, tab):
        self.tab, self.scroll = tab, 0

    def draw_clock(self):
        g = self.game
        minute = int(g.minute)
        season = seasons.YEAR[g.season]
        x,y = 707,21
        hover = pg.Rect(682,5,184,54).collidepoint(self.pointer())
        if hover:
            pg.draw.rect(self.screen,CARD,(682,5,184,54),border_radius=7)
        if self.menu is None and g.state=="play":
            self.buttons.append((pg.Rect(682,5,184,54),self.show_calendar,True))
        dusk.clock_icon(self.screen,x,y+8,seasons.bloom(g),season.color)
        label = "查看四季和天气" if hover else f"{season.name}  ·  第{g.day}天"
        self.text(label,729,8,14 if g.day<100 else 12,season.color)
        self.text(seasons.clock(minute),728,27,18,GOLD)
        self.text(g.weather_name,796,30,14,TEXT)
        self.text("›",850,18,18,MUTED)
        if not hover and g.day<10000:
            for i in range(seasons.DAYS):
                pg.draw.circle(self.screen,season.color if i<=(g.day-1)%seasons.DAYS else (58,91,91),
                               (822+10*i,17),3)

    def show_calendar(self):
        self.calendar_index = self.game.season
        self.menu = "calendar"

    def draw_calendar(self):
        g = self.game
        selected = getattr(self,"calendar_index",g.season)
        now = seasons.YEAR[selected]
        self.draw_world()
        self.screen.set_clip(None)
        veil = pg.Surface(self.screen.get_size(),pg.SRCALPHA)
        veil.fill((6,20,29,182))
        self.screen.blit(veil,(0,0))
        pg.draw.rect(self.screen,(20,41,46),(266,103,748,506),border_radius=12)
        pg.draw.line(self.screen,now.color,(281,104),(997,104),2)
        self.text("岛上的四季",310,139,27,GOLD)
        self.text(f"每季 {seasons.DAYS} 天    ·    21 点休息",754,151,15,MUTED)
        for i,s in enumerate(seasons.YEAR):
            x = 310+i*168
            on = selected==i
            box = pg.Rect(x,207,154,95)
            self.buttons.append((box,lambda n=i:setattr(self,"calendar_index",n),True))
            background = (44,77,76) if on else (35,63,65) if box.collidepoint(self.pointer()) else CARD
            pg.draw.rect(self.screen,background,box,border_radius=6)
            tree = flora.tree("阔叶树",2,int(self.elapsed*2)%4,i)
            self.screen.blit(tree,(x+107,237))
            self.text(s.name+"季",x+16,219,20,s.color)
            self.text(seasons.clock(s.sunset)+" 日落",x+16,260,15,TEXT if on else MUTED)
            if on:
                pg.draw.line(self.screen,s.color,(x+16,300),(x+138,300),2)
            if g.season==i:
                self.text("今天",x+66,225,13,s.color)
        self.text(now.detail,310,324,17,now.color)
        self.text(now.evening,310,356,15,TEXT)
        self.text("日落后采药草会得到月露花，再找一枚扇贝壳和一根藤蔓，就能编一盏随身灯。",310,389,15,TEXT)
        pg.draw.line(self.screen,(59,85,87),(310,436),(968,436))
        for i in range(3):
            day = g.day+i
            s = seasons.YEAR[seasons.index(day,g.start_season)]
            x = 310+225*i
            self.text(("今天","明天","后天")[i],x,454,14,MUTED)
            self.text(f"{s.name}  ·  第 {day} 天   {seasons.forecast(day,g.start_season)}",x,480,16,s.color)
        self.button("回到岛上   Esc",(806,539,162,42),self.back,active=True)
        self.text("时间已暂停",310,547,14,MUTED)

    def reset_notes(self):
        self.read_parts = 0
        self.lamp_page = False
        self.scrap = None
        self.box_revision = None

    def focus_salvage(self,p):
        if self.game.tile(*p).seen:
            self.selected = p
            self.camera = list(self.game.world_position(*p))

    def draw_lamp_notes(self):
        g = self.game
        for i,part in enumerate(beacon.PARTS):
            x = 980+i*72
            known = i in g.lamp_parts
            self.button("",(x,249,64,57),lambda n=i:setattr(self,"scrap",n),
                        known,active=self.scrap==i)
            if known:
                pic = shorelight.icon(i,3)
                self.screen.blit(pic,pic.get_rect(center=(x+32,277)))
            else:
                self.text("？",x+23,263,18,MUTED)
        # A paper slip between the indexed parts and the location controls.
        pg.draw.rect(self.screen,(238,219,178),(980,317,280,137),border_radius=4)
        pg.draw.line(self.screen,(201,170,128),(991,352),(1249,352))
        pg.draw.polygon(self.screen,(180,149,108),[(1245,454),(1260,440),(1245,440)])
        if self.scrap is None:
            name,dated,note = "守灯人的交班簿","缺了四页","海边的漂流补给箱上系着布条。\n用木石锤敲开箱子，找回失散的\n书页和旧灯零件。"
        else:
            name,dated,note,_ = beacon.PARTS[self.scrap]
        self.text(name,993,324,16,(86,52,39))
        self.text(dated,1247-self.assets.font(13).size(dated)[0],327,13,(134,83,56))
        self.text(note,993,361,14,(68,53,46),253)
        if g.lamp_site:
            self.text("灯已点亮  ·  救援信号积累加快 25%",982,466,15,GOLD)
            self.text("仍需望远镜、求救标记和燃烧的篝火。",982,490,13,MUTED)
            self.button("眺望岸灯",(980,517,280,39),lambda:self.focus_salvage(g.lamp_site))
        elif len(g.lamp_parts)==len(beacon.PARTS):
            self.text("灯架  ·  原木 ×1    藤蔓 ×1",982,466,15,GOLD)
            ready = beacon.suitable(g,self.selected) and not g.boating
            self.text(g.shortage(beacon.COST) or "在紧挨海水的空沙滩上把灯装起来。",982,490,14,TEXT)
            self.button("修建岸灯" if ready else "请先靠岸" if g.boating else "请选择临海的空沙滩",
                        (980,517,280,39),lambda:self.command("beacon"),ready)
        else:
            if self.box_revision!=g.changed:
                self.boxes = [p for p,i in beacon.boxes(g) if i not in g.lamp_parts]
                self.box_revision = g.changed
            visible = [p for p in self.boxes if g.tile(*p).seen]
            if visible:
                p = min(visible,key=lambda q:math.dist(g.position,q))
                self.text("已经见过的箱子，可在海图上找到。",982,472,15,TEXT)
                self.button("看看最近的补给箱",(980,517,280,39),lambda:self.focus_salvage(p))
            elif self.boxes:
                p = min(self.boxes,key=lambda q:math.dist(g.position,q))
                self.text("沿岸寻箱",982,468,16,GOLD)
                self.text("从我这里往画面"+beacon.bearing(g.position,p)+"，沿着海岸找找。",982,496,14,TEXT,274)
                self.text("发现后，海图会记下它的位置。",982,535,13,MUTED)

    def draw_notes(self):
        g = self.game
        if not hasattr(self,"read_parts"):
            self.reset_notes()
        if self.read_parts<len(g.lamp_parts):
            self.lamp_page,self.scrap = True,g.lamp_parts[-1]
            self.read_parts = len(g.lamp_parts)
        for i,(label,count) in enumerate((("第三声铃响",f"{len(g.memories)}/3"),
                                          ("留一盏灯",f"{len(g.lamp_parts)}/4"))):
            self.button(label+"  "+count,(980+144*i,205,136,34),
                        lambda n=i:setattr(self,"lamp_page",bool(n)),active=i==self.lamp_page)
        if self.lamp_page:
            self.draw_lamp_notes()
            return
        self.text("海滩、淡水岸与高地，各藏着一件遗物。",983,241,13,MUTED)
        for i,(item,(name,story)) in enumerate(forage.STORY.items()):
            y = 266+i*80
            got = item in g.memories
            if got:
                keepsakes.draw_icon(self.screen,item,995,y+11)
            self.text(name if got else f"未发现  ·  {i+1}",1016,y,15,GOLD if got else MUTED)
            self.text(story if got else forage.HINTS[item],983,y+24,13,TEXT,273)
        self.text("风一来，小铃就替我跟海上打招呼。" if g.own(forage.CHIME) else
                  "收齐后，在「野外手工」编一串归岸风铃。",983,510,13,GOLD,274)
        self.text("捕捉  F     "+"    ".join(f"{n} {g.catches.get(n,0)}" for n in critters.NET),
                  983,541,14,TEXT,274)

    def show_treehouse(self):
        self.set_tab("建造")
        self.scroll = self.scroll_limit()
        self.game.notify("从梯子开始，再搭平台和树屋。")

    def walk_only(self):
        return (self.game.state == "play" and pg.get_init()
                and bool(pg.key.get_mods() & pg.KMOD_SHIFT))

    def preview_walk(self, target):
        """Show only fully known routes. Do no pathfinding on a stationary cursor."""
        g = self.game
        lake = bool(target and g.tile(*target).seen and g.tile(*target).art == LAKE)
        fire = bool(target and g.tile(*target).seen and g.tile(*target).obj in FIREPITS)
        if (not target or g.route or g.job or g.boating or g.swimming or g.minute >= seasons.BEDTIME
                or target == g.position or not (lake or fire or g.walkable(*target))):
            self.preview_key, self.preview_steps = None, ()
            return
        t = g.tile(*target)
        if not lake and not self.walk_only() and (t.unfinished or t.obj in (29, 38) or g.freshwater(t)):
            self.preview_key, self.preview_steps = None, ()
            return
        key = g.changed, g.position, target
        if key != self.preview_key:
            self.preview_key = key
            self.preview_steps = g.path(target, adjacent=lake or fire, known_only=True) or ()
        for step in self.preview_steps:
            last = step == self.preview_steps[-1]
            if (last and not self.walk_only() and (find:=g.find_at(step))
                    and self.object_at(self.pointer())==step):
                step = g.pickup_aim(step,find,self.preview_steps)
            pos = tuple(round(v) for v in self.to_screen(*g.world_position(*step)))
            if last and len(self.preview_steps)==1:
                continue
            pg.draw.circle(self.screen, relief.INK, pos, 3)
            pg.draw.circle(self.screen, relief.CREAM, pos, 2)

    def animal_at(self,pos):
        for rect,home,image,start in reversed(getattr(self,"animal_hits",())):
            if rect.collidepoint(pos) and home in self.game.animals:
                point = int(pos[0]-rect.x),int(pos[1]-rect.y)
                if image.get_at(point)!=image.get_colorkey() and not self.object_at(pos,start):
                    return home

    def object_at(self, pos, start=0):
        for rect, tile, image in reversed(self.hitboxes[start:] if start else self.hitboxes):
            if rect.collidepoint(pos):
                local = int(pos[0] - rect.x), int(pos[1] - rect.y)
                if image and (image.get_at(local).a==0 or image.get_at(local)==image.get_colorkey()):
                    continue
                return tile
        return None

    def inspected_tile(self):
        pointer = self.pointer()
        if (0 <= pointer[0] < 960 and 64 <= pointer[1] < 658
                and not self.dragging and not chart.location(pointer, False)):
            if self.walk_only():
                return self.pick(pointer)
            if self.animal_at(pointer):
                return None
            return self.object_at(pointer) or self.pick(pointer)
        return None

    def draw_elevation(self, compact=False):
        pos=self.inspected_tile()
        label="指向" if pos is not None else "选中"
        if pos is None:
            pos=self.selected
        if not pos or not self.game.tile(*pos).seen:
            return
        tile=self.game.tile(*pos)
        height = relief.target_metres(self.game, pos)
        if pos == self.game.position:
            label = "脚下"
        if compact:
            self.text(f"{label} {height} 米",1170,576,13,TEXT)
            return
        terrain = relief.caption(tile)
        if tile.art in (0,2,4):
            zone = habitats.zone(self.game.seed,*pos,tile)
            terrain = habitats.NAMES[zone]
            if tile.obj in TIMBER:
                terrain = habitats.tree_name(self.game,*pos) + " · " + terrain
            elif tile.obj == 34:
                terrain = "大树 · " + terrain
        summary = f"{label}  {terrain}  {height} 米"
        if pos != self.game.position:
            summary += f"   ·   {relief.relative(self.game, pos)}"
        size = 14 if self.assets.font(14).size(summary)[0] <= 284 else 13
        self.text(summary, 980, 601, size, TEXT)
        wait = ecology.wait_label(self.game,pos)
        if self.game.plant and not (self.game.swimming or self.game.boating):
            hint = garden.problem(self.game,pos)
            if not hint:
                chance,tip = garden.rating(self.game,pos)
                hint = f"成活 {chance}%  ·  {tip}"
            self.text(hint,980,624,13,GOLD,278)
        elif wait:
            self.text("这处已搜过  ·  "+wait+"再来",980,624,13,MUTED)
        elif pos in self.game.patches and self.game.patches[pos].items:
            self.text(f"还剩 {len(self.game.patches[pos].items)} 件  ·  可以接着搜索",980,624,13,GOLD)
        elif tile.kind:
            self.text(f"坡面  {relief.height_range(tile)}    上坡方向",980,624,13,MUTED)
            relief.arrow(self.screen,(1180,633),tile.kind)
        elif tile.art==4 and tile.obj==-1 and tile.cache<0:
            if self.game.find_at(pos) in (*forage.STORY,forage.MARK,forage.WOODPILE):
                self.text("湿润平地  ·  先收好地上的物件",980,624,13,GOLD)
            else:
                self.text("湿润平地  ·  可用石锄开垦农田",980,624,13,GOLD)
        else:
            self.text("右键拖动视角    滚轮缩放    空格回到人物", 980, 624, 13, MUTED)

    def toggle_map(self):
        if self.game.state != "play":
            return
        self.buttons.clear()
        self.dragging = False
        self.map_open = not self.map_open

    def nearby_find(self):
        g = self.game
        if self.selected != g.position or g.boating:
            return None
        t = g.tile(*g.position)
        if t.obj != -1 or t.cache >= 0 or g.find_at(g.position):
            return None
        return next((p for p in g.neighbors(*g.position) if g.find_at(p)),None)

    def interact(self):
        g = self.game
        p,_,keys,_ = quickbar.focus(self)
        t = g.tile(*p)
        if t.obj in (36,37) and (g.boating or g.swimming):
            if not g.own(encounters.cargo(t.obj)):
                return quickbar.run(self,"salvage",p)
            if g.boating and self.selected==p:
                return quickbar.run(self,"inspect",p)
        if g.swimming:
            return g.request("ashore")
        if g.boating:
            if g.tile(*self.selected).art!=1:
                return quickbar.run(self,"land",self.selected)
            if "land" in keys:
                return quickbar.run(self,"land",p)
            return g.request("search",g.position)
        if "uproot" in keys and getattr(self,"transplant",False):
            return quickbar.run(self,"uproot",p)
        for key in ("gather","open","build","feed","light","board"):
            if key in keys:
                return quickbar.run(self,key,p)
        if t.obj in TREES:
            return quickbar.run(self,"search",p)
        if self.selected==p:
            if t.obj in (29,38):
                return quickbar.run(self,"eat",p)
            if g.freshwater(t):
                return quickbar.run(self,"drink",p)
        if near := self.nearby_find():
            return quickbar.run(self,"gather",near)
        return self.command("search")

    def enter_journey(self, game):
        self.game = game
        self.reel_mouse = None
        self.transplant = bool(game.plant)
        self.reset_notes()
        self.handwork = False
        self.active_journey = True
        self.selected = game.position
        self.camera = list(self.focus_position())
        self.map_open = self.dragging = self.walking = False
        self.autosave_time = self.journal_scroll = self.fire_scroll = 0
        self.actionbar = ActionBar()
        self.focus_object = self.lock_object = self.fuel_order = self.auto_selected = None
        self.buttons.clear()
        self.hitboxes.clear()
        self.animal_hits = []
        self.chart_cache.clear()
        self.preview_key, self.preview_steps = None, ()
        self.set_tab("行动")
        self.terrain_key = None
        self.save_error = ""
        self.menu = None

    def new_game(self):
        try:
            new = Game()
            new.start_season = self.first_season
            waters.waterline(new)
            if self.can_save() and not self.save_game():
                return
            snapshot(self.save_path, archive=True)
            new.save(self.save_path)
            self.enter_journey(new)
        except (OSError, ValueError) as error:
            self.save_error = f"未能建立新旅程，原进度已保留。{error}"

    def ask_new_game(self):
        self.save_error = ""
        self.menu = "confirm"

    def show_backups(self):
        try:
            self.backup_paths = backups(self.save_dir)
            self.backup_labels = {p: describe(p) for p in self.backup_paths}
            self.backup_page = 0
            self.menu = "backups"
            self.save_error = "" if self.backup_paths else "还没有备份。第二次保存后，这里会保留上次进度。"
        except OSError as error:
            self.save_error = f"无法读取备份。{error}"

    def restore_backup(self, path):
        try:
            recovered = Game.load(path)
            snapshot(self.save_path, archive=True)
            recovered.save(self.save_path)
            self.enter_journey(recovered)
            if recovered.state != "critical":
                recovered.notify("已恢复备份。")
        except (ValueError, OSError, KeyError, TypeError) as error:
            self.save_error = f"无法恢复这份备份。{error}"

    def load_game(self):
        try:
            self.enter_journey(Game.load(self.save_path))
        except (ValueError, OSError, KeyError, TypeError) as error:
            self.save_error = f"读取存档失败，{error}"

    def can_save(self):
        # A finished run must not replace the last playable checkpoint.
        return self.active_journey and self.game.state not in ("dying", "dead", "credits")

    def save_game(self):
        if not self.can_save():
            return False
        try:
            snapshot(self.save_path)
            self.game.save(self.save_path)
            self.save_error = "旅程已保存。"
            return True
        except (ValueError, OSError) as error:
            self.save_error = f"保存失败，{error}"
            return False

    def import_legacy(self):
        from .legacy import import_save
        try:
            from .filedialog import choose_legacy_save
            filename = choose_legacy_save(pg.display.get_wm_info()["window"])
            if not filename:
                return
            self.save_dir.mkdir(parents=True, exist_ok=True)
            snapshot(self.save_path, archive=True)
            game = import_save(filename, self.save_path)
            self.enter_journey(game)
        except Exception as error:
            self.save_error = f"导入失败，{error}"

    def adjust_audio(self, key, amount):
        try:
            self.audio.adjust(key, amount)
            self.save_error = ""
        except OSError:
            self.save_error = "音量已调整，但无法写入设置。请检查存档目录和磁盘空间。"

    def draw_menu(self):
        if self.menu=="passage":
            voyage.draw(self)
            return
        if self.menu=="calendar":
            self.draw_calendar()
            return
        self.screen.fill(BG)
        season = self.first_season if self.menu=="confirm" else self.game.season
        self.shore.draw(self.screen,self.elapsed,season)
        self.text("余岸", 97, 103, 64, GOLD)
        self.text("Stillshore", 247, 135, 33, GOLD)
        self.text("在荒岛上，重新拾起生活。", 100, 208, 21)
        pg.draw.line(self.screen, (82, 118, 112), (100, 261), (385, 261))
        self.text(f"版本  {__version__}", 100, 655, 13, MUTED)
        if self.menu == "settings":
            for i, (key, value) in enumerate(self.audio.mix.items()):
                y = 320 + i * 70
                self.text(f"{key}  {int(value * 100)}%", 100, y + 10, 19, GOLD)
                self.button("－", (320, y, 60, 45), lambda k=key: self.adjust_audio(k, -.1))
                self.button("＋", (390, y, 60, 45), lambda k=key: self.adjust_audio(k, .1))
            self.button("返回", (100, 550, 285, 48), lambda: setattr(self, "menu", "pause"))
        elif self.menu == "backups":
            self.text("选择要恢复的旅程", 100, 282, 19, GOLD)
            self.text("恢复前会自动备份当前进度。", 355, 286, 14, MUTED)
            first = self.backup_page * 4
            for i, path in enumerate(self.backup_paths[first:first + 4]):
                self.button(self.backup_labels[path], (100, 325 + i * 48, 532, 42),
                            lambda p=path: self.restore_backup(p))
            self.button("返回", (100, 528, 125, 44), self.back)
            self.button("上一页", (237, 528, 125, 44), lambda: setattr(self, "backup_page", self.backup_page - 1), first > 0)
            self.button("下一页", (374, 528, 139, 44), lambda: setattr(self, "backup_page", self.backup_page + 1), first + 4 < len(self.backup_paths))
        elif self.menu == "confirm":
            self.text("在哪个季节上岸？",100,284,22,GOLD)
            self.text(f"每季 {seasons.DAYS} 天  ·  四季循环  ·  每晚 21 点休息",100,322,15,MUTED)
            for i,s in enumerate(seasons.YEAR):
                self.button("  "+s.name,(100+i*90,358,80,42),
                            lambda n=i:setattr(self,"first_season",n),active=i==self.first_season)
            season = seasons.YEAR[self.first_season]
            self.text(f"{seasons.clock(season.sunset)} 日落   "+season.detail,100,414,15,season.color)
            self.text(season.evening,100,444,15,TEXT)
            backup = self.can_save() or self.save_path.exists()
            self.button("备份并开始新旅程" if backup else "开始新旅程",(100,502,231,48),self.new_game,active=True)
            self.button("返回",(342,502,109,48),self.back)
            if backup:
                self.text("当前旅程会自动备份，可从「恢复备份」找回。",100,565,14,MUTED)
        else:
            if self.menu == "pause":
                self.button("继续旅程", (100, 325, 285, 48), lambda: setattr(self, "menu", None))
                self.button("保存旅程", (100, 390, 285, 48), self.save_game, self.can_save())
            else:
                if self.saved_summary:
                    self.text(self.saved_summary, 100, 282, 14, MUTED)
                has_save = bool(self.saved_summary)
                self.button("继续旅程", (100, 325, 285, 48), self.load_game, has_save, active=has_save)
                self.button("新的旅程", (100, 390, 285, 48), self.ask_new_game, active=not has_save)
                self.button("导入旧版存档", (100, 520, 285, 48), self.import_legacy)
                self.button("恢复备份", (401, 520, 180, 48), self.show_backups)
            self.button("保存并退出" if self.can_save() else "退出游戏", (100, 455, 285, 48), self.quit)
            if self.menu == "pause":
                self.button("回到主菜单", (401, 390, 180, 48), self.return_to_title)
                if self.save_error.startswith("保存失败"):
                    self.button("不保存，直接退出", (401, 455, 180, 48), lambda: setattr(self, "running", False))
                self.button("新的旅程", (100, 520, 285, 48), self.ask_new_game)
                self.button("声音设置", (410, 520, 285, 48), lambda: setattr(self, "menu", "settings"))
        self.text(self.save_error, 100, 600, 16, GOLD, 1050)

    def back(self):
        self.save_error = ""
        self.dragging = False
        if self.map_open:
            self.map_open = False
        elif self.menu in ("calendar","passage"):
            self.menu = None
        elif self.menu in ("settings", "confirm", "backups"):
            self.menu = "pause" if self.active_journey else "start"
        elif self.menu != "start":
            self.menu = None if self.menu == "pause" else "pause"
        self.buttons.clear()

    def return_to_title(self):
        if self.can_save() and not self.save_game():
            self.menu = "pause"
            return
        self.active_journey = False
        self.saved_summary = describe(self.save_path, current=True) if self.save_path.exists() else ""
        self.menu = "start"
        self.save_error = ""
        self.buttons.clear()

    def draw_night(self):
        self.screen.fill((10, 22, 35))
        pg.draw.rect(self.screen, (19, 34, 42), (104, 67, 1072, 588))
        pg.draw.line(self.screen, GOLD, (104, 67), (1176, 67), 2)
        season = seasons.YEAR[self.game.season]
        self.text(f"{season.name}   ·   第 {self.game.day} 天", 145, 91, 13, season.color)
        tomorrow = self.game.day+1
        start = self.game.start_season
        next_season = seasons.YEAR[seasons.index(tomorrow,start)]
        self.text(f"明日   {next_season.name}  ·  {seasons.forecast(tomorrow,start)}    {seasons.clock(next_season.sunset)} 日落",
                  782,115,16,next_season.color)
        self.text(next_season.detail,782,148,14,MUTED)
        self.text("夜晚的手记", 145, 118, 25)
        self.text("收工，躺好。今天这一天，我得自己念叨两句。", 145, 158, 13, MUTED)
        self.screen.set_clip((145, 210, 570, 230))
        y = 210 - self.journal_scroll
        for line in self.game.journal.summary(self.game):
            y = self.text(line, 145, y, 16, TEXT, 570) + 12
        self.journal_max_scroll = max(0, y + self.journal_scroll - 440)
        self.screen.set_clip(None)
        self.text("睡前嘀咕 · 滚轮翻阅", 145, 445, 12, MUTED)
        pg.draw.rect(self.screen, CARD, (755, 203, 380, 230))
        self.text("今日收获", 781, 222, 16, GOLD)
        haul = [(NAMES.get(i,"物资"),n) for i,n in self.game.journal.loot.items()]
        haul.extend((part[0],1) for i,part in enumerate(beacon.PARTS)
                    if f"lamp{i}" in self.game.journal.events)
        rows = max(5,(len(haul)+1)//2)
        spacing = min(28,163//rows)
        for index, (name, count) in enumerate(haul):
            x = 781 + index // rows * 170
            y = 254 + index % rows * spacing
            self.text(f"{name}   +{count}", x, y, max(11,min(14,spacing-3)))
        pg.draw.rect(self.screen, CARD, (145, 480, 990, 100))
        self.text(self.game.journal.closing(self.game), 165, 493, 16, GOLD, 945)
        if self.game.state_time >= 4:
            self.button("睡醒，继续新一天", (780, 595, 350, 40), self.game.morning)

    def call_rescue(self):
        if self.game.signal<rescue.RESCUED:
            return voyage.open_log(self)
        from .cinematics import start_rescue
        start_rescue(self.game)

    def advance_rescue(self, dt):
        from .cinematics import advance_rescue
        advance_rescue(self.game, dt)

    def quit(self):
        if self.can_save() and not self.save_game():
            self.menu = "pause"
            return
        self.running = False

    def steer(self,dx,dy,dt):
        # An E press while steering toward a hull must survive that held key.
        # Releasing it or pressing a different direction allows steering again.
        g = self.game
        task = g.job or g.queued
        wreck = task and task.name in ('inspect','search') and g.tile(*task.target).obj in (36,37)
        direction = (dx,dy)
        if not wreck or not (dx or dy):
            self.hold_course = None
        elif getattr(self,'hold_course',None)==direction:
            return False
        elif pg.K_e in self.processed_keys or getattr(self,'walking_course',None)==direction and getattr(self,'hold_course',None) is None:
            self.hold_course = direction
            return False
        self.walking_course = direction if dx or dy else None
        return g.keyboard(dx,dy,dt)

    def run(self, frames=None, screenshot=None):
        count = 0
        while self.running:
            dt = min(.1, self.clock.tick(60) / 1000)
            self.frame_dt = dt
            if self.menu=="passage" and self.reply_start is not None and not self.focused:
                self.reply_start += dt
            self.elapsed += dt
            self.walking = False
            self.processed_keys.clear()
            previous_game, previous_day = self.game, self.game.day
            for event in pg.event.get():
                self.event(event)
                if not self.running:
                    break
            if not self.running:
                break
            pressed, held = self.native_keys.poll() if self.native_keys else (set(), set())
            for key in pressed:
                self.shortcut(key)
            paused = bool(self.menu or self.map_open or not self.focused)
            if not paused:
                keys = pg.key.get_pressed()
                cast = self.game.job
                self.game.pulling = bool(cast and cast.duel and not handfish.active(cast) and (keys[pg.K_SPACE] or pg.K_SPACE in held or self.reel_mouse is cast))
                if self.reel_mouse is not cast:
                    self.reel_mouse = None
                self.game.sneaking = bool(keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]
                                          or pg.K_LSHIFT in held or pg.K_RSHIFT in held)
                dx = int(keys[pg.K_d] or keys[pg.K_RIGHT] or pg.K_d in held or pg.K_RIGHT in held) - int(keys[pg.K_a] or keys[pg.K_LEFT] or pg.K_a in held or pg.K_LEFT in held)
                dy = int(keys[pg.K_s] or keys[pg.K_DOWN] or pg.K_s in held or pg.K_DOWN in held) - int(keys[pg.K_w] or keys[pg.K_UP] or pg.K_w in held or pg.K_UP in held)
                # Let the short reach or swing complete when F is pressed mid-stride.
                if fishtrack.active(cast):
                    dx = dy = 0
                elif handfish.active(cast):
                    handfish.steer(cast,dx,dt)
                    dx = dy = 0
                elif not (waters.busy(self.game) or cast and cast.name in ("catch","ashore","swim")):
                    self.walking = self.steer(dx, dy, dt)
                if self.walking:
                    self.fuel_order = None
                    self.lock_object = None
                    self.selected = self.game.position
                if dx or dy:
                    self.direction = actor.heading(dx,dy)
                elif self.game.route:
                    target = project(*self.game.route_aim())
                    current = project(self.game.x, self.game.y)
                    vx, vy = target[0] - current[0], target[1] - current[1]
                    self.direction = actor.heading(vx,vy)
                was_intro = self.game.state == "intro"
                swimming,boating,plant = self.game.swimming,self.game.boating,self.game.plant
                self.game.update(dt)
                if self.game.swimming!=swimming or self.game.boating!=boating:
                    self.lock_object = self.auto_selected = None
                    self.selected = self.game.position
                    self.set_tab("行动")
                if plant and not self.game.plant:
                    self.transplant = False
                if was_intro:
                    self.camera = list(self.focus_position())
                self.autosave_time += dt
                new_day = previous_game is self.game and self.game.day != previous_day
                if self.can_save() and (self.autosave_time >= 60 or new_day):
                    if not self.save_game():
                        if self.game.state == "critical":
                            self.menu = "pause"
                        else:
                            self.game.notify(self.save_error)
                    self.autosave_time = 0
                if new_day:
                    self.journal_scroll = 0
                if self.walking or self.game.route or self.game.approaching_pickup() or self.game.state.startswith("rescue"):
                    wx, wy = self.game.world_position()
                    if self.game.state in ("rescue_approach","rescue_depart"):
                        sx,sy = self.game.rescue["ship"]
                        # Pan only partway offshore. Keep the island in frame.
                        k = min(.40,115/max(1,math.dist((wx,wy),(sx,sy))))
                        wx += (sx-wx)*k
                        wy += (sy-wy)*k
                    factor = min(1, dt * 6)
                    self.camera[0] += (wx - self.camera[0]) * factor
                    self.camera[1] += (wy - self.camera[1]) * factor
            self.audio.update(self.game, dt, paused and (self.menu!="passage" or not self.focused))
            self.buttons = []
            if self.menu:
                self.draw_menu()
            elif self.game.state == "night":
                self.draw_night()
            elif self.game.state in ("credits", "dead"):
                self.screen.fill(BG)
                if self.game.state=="credits" and self.game.lamp_site:
                    shorelight.ending(self.screen,self.elapsed)
                    line = "小满，今晚往你的簿子上再添一个。回家了。"
                    self.text(line,640-self.assets.font(21).size(line)[0]//2,181,21,GOLD)
                else:
                    self.text("每一次漂流，都是新的开始。" if self.game.state == "credits" else "这段旅程结束了。", 440, 150, 25, GOLD)
                self.text("中文改进版主创", 580, 230, 14, MUTED)
                self.text("Owfulw 哦好风", 530, 270, 27, GOLD)
                self.text("原作 Dirk Plate · C++ 移植 Lukas Dürrenberger", 400, 350, 16, MUTED)
                self.button("返回主菜单", (466, 450, 340, 50), self.return_to_title)
            elif self.map_open:
                self.draw_chart()
            else:
                self.draw_world()
                self.draw_panel()
                if self.game.state == "intro":
                    self.buttons.clear()
                    lines = ("远处有片海岸……先靠近看看。", "糟了，船身撞上了礁石！", "得游到岸边。再坚持一下。")
                    stage = 0 if self.game.state_time < 3 else 1 if self.game.state_time < 5 else 2
                    self.text(lines[stage], 180, 495, 20, GOLD)
                    self.button("跳过开场", (340, 550, 250, 45), self.skip_intro)
                if self.game.state == "dying":
                    self.text("这次，我没能撑过去……", 300, 500, 20, GOLD)
                if self.game.state == "critical":
                    self.buttons.clear()
                    pg.draw.rect(self.screen, CARD, (300, 230, 680, 240))
                    self.text("身体快撑不住了", 340, 260, 25, GOLD)
                    self.text(self.game.notice, 340, 315, 17, TEXT, 590)
                    self.button("知道了，先照顾自己", (340, 395, 590, 45), lambda: setattr(self.game, "state", "play"))
            width, height = self.window.get_size()
            scale = min(width / 1280, height / 720)
            size = round(1280 * scale), round(720 * scale)
            self.window.fill((0, 0, 0))
            self.window.blit(pg.transform.scale(self.screen, size), ((width - size[0]) // 2, (height - size[1]) // 2))
            pg.display.flip()
            count += 1
            if frames and count >= frames:
                if screenshot:
                    pg.image.save(self.screen, str(screenshot))
                break
        pg.quit()

    def skip_intro(self):
        self.game.finish_intro()
        self.camera = list(self.game.world_position())
        self.buttons.clear()

    def shortcut(self, key):
        if key in self.processed_keys:
            return
        now = time.monotonic()
        if now - self.shortcut_times.get(key, -1) < .12:
            return
        self.shortcut_times[key] = now
        self.processed_keys.add(key)
        if self.menu=="passage":
            return voyage.key(self,key)
        if getattr(self,"fuel_order",None) and not self.menu:
            if key==pg.K_ESCAPE:
                self.fuel_order = None
            return
        if key == pg.K_ESCAPE:
            self.reel_mouse = None
            self.game.pulling = False
            self.back()
        elif not self.menu and self.game.state == "play":
            if key == pg.K_m:
                self.toggle_map()
            elif key == pg.K_h:
                self.toggle_contours()
            elif key == pg.K_SPACE:
                if not self.map_open and rhythm.tap(self.game):
                    return
                self.recenter()
            elif self.map_open:
                return
            elif key==pg.K_r:
                self.call_rescue()
            elif key==pg.K_TAB:
                quickbar.focus(self,True)
            elif self.game.swimming and key==pg.K_f:
                if fishtrack.active(self.game.job):
                    return
                if handfish.active(self.game.job):
                    rhythm.tap(self.game)
                else:
                    self.game.request("scoop")
            elif key == pg.K_e and not self.map_open:
                self.interact()
            elif key == pg.K_f:
                self.game.request("catch",critters.closest(self.game))
            elif key in (pg.K_b, pg.K_i, pg.K_c):
                self.set_tab({pg.K_b: "建造", pg.K_i: "背包", pg.K_c: "制作"}[key])
            elif key == pg.K_j:
                self.command("bandage")
            elif key == pg.K_k:
                self.command("drink", 180)
            elif key == pg.K_F5:
                self.save_game()
                self.game.notify(self.save_error)

    def hold_gauge(self):
        j = self.game.job
        if fishtrack.active(j) and not j.duel["resolved"]:
            self.reel_mouse = j
            self.game.pulling = True

    def event(self, event):
        if event.type == pg.QUIT:
            self.quit()
        elif event.type == pg.WINDOWFOCUSLOST:
            self.reel_mouse = None
            self.game.pulling = False
            self.focused, self.dragging = False, False
        elif event.type == pg.WINDOWFOCUSGAINED:
            self.focused = True
        elif event.type == pg.KEYDOWN:
            self.shortcut(event.key)
        elif event.type == pg.MOUSEWHEEL:
            if self.menu or self.map_open:
                return
            if self.game.state == "night":
                self.journal_scroll = max(0, min(self.journal_max_scroll, self.journal_scroll - event.y * 45))
            elif self.game.state == "play":
                if pg.Rect(972, 95, 304, 52).collidepoint(self.pointer()):
                    self.fire_scroll = max(0, self.fire_scroll - event.y)
                elif self.pointer()[0] >= 960:
                    step = {"建造": 85, "制作": 80}.get(self.tab, 32)
                    self.scroll = max(0, min(self.scroll_limit(), self.scroll - event.y * step))
                    self.buttons.clear()
                else:
                    point = self.pointer()
                    before = self.world_pointer(point)
                    self.zoom = round(min(2.0, max(1.0, self.zoom + event.y * .1)), 1)
                    after = self.world_pointer(point)
                    self.camera = [self.camera[i] + before[i] - after[i] for i in (0, 1)]
        elif (event.type==pg.MOUSEMOTION and not self.dragging and not self.menu
              and not self.map_open and handfish.active(self.game.job)):
            from .fieldwork import follow_pointer
            follow_pointer(self.game.job,self.logical_point(event.pos))
        elif event.type == pg.MOUSEBUTTONDOWN:
            pos = self.logical_point(event.pos) if hasattr(event, "pos") else self.pointer()
            if event.button == 1:
                if getattr(self,"fuel_order",None) and not self.menu and not getattr(self,"fuel_rect",pg.Rect(0,0,0,0)).collidepoint(pos):
                    self.fuel_order = None
                    self.buttons.clear()
                    return
                for rect, callback, enabled in reversed(self.buttons):
                    if enabled and rect.collidepoint(pos):
                        callback()
                        self.buttons.clear()
                        return
                if self.map_open:
                    target = chart.location(pos, True)
                    if target and self.game.tile(*target).seen:
                        self.camera = list(self.game.world_position(*target))
                        self.toggle_map()
                    return
                if not self.menu and self.game.state == "play" and chart.location(pos, False):
                    self.toggle_map()
                    return
                if not self.menu and self.game.state == "play" and pos[0] < 960 and 64 < pos[1] < 658:
                    if fishtrack.active(self.game.job):
                        self.hold_gauge()
                        return
                    self.lock_object = self.auto_selected = None
                    walk_only = self.walk_only()
                    if self.game.swimming:
                        if not walk_only:
                            for rect,p in getattr(self,"fish_hits",[]):
                                if rect.collidepoint(pos):
                                    self.game.request("scoop",p)
                                    return
                        target = self.pick(pos)
                        if target and self.game.tile(*target).seen:
                            self.selected = target
                            if self.game.tile(*target).obj in (36,37) and not walk_only:
                                self.game.request("salvage",target)
                            else:
                                self.game.move_to(target)
                        return
                    if not walk_only and not self.game.boating and (home := self.animal_at(pos)):
                        self.game.request("catch",home)
                        return
                    target = None if walk_only else self.object_at(pos)
                    object_hit = target is not None
                    target = target or self.pick(pos)
                    if target and self.game.tile(*target).seen:
                        self.selected = target
                        t = self.game.tile(*target)
                        if (not walk_only and not self.game.boating and self.game.own(C["ROHSCHAUFEL"])
                                and getattr(self,"transplant",False) and garden.source(self.game,target)
                                and t.art in (0,2,4) and (t.obj in (-1,29)) and t.cache<0):
                            # Select first: eating or picking would destroy the requested specimen.
                            return
                        elif walk_only:
                            self.game.move_to(target)
                        elif self.game.boating and t.art!=1:
                            self.lock_object = target
                            self.game.move_to(target)
                        elif t.obj in (36,37) and self.game.boating:
                            self.game.request("salvage",target)
                        elif object_hit and t.cache>=0 and not self.game.boating and self.game.own(C["ROHHAMMER"]):
                            self.game.request("open",target)
                        elif object_hit and self.game.find_at(target):
                            self.game.request("gather",target)
                        elif t.unfinished:
                            self.command("build")
                        elif object_hit and t.obj in (29,38):
                            if t.fallow or botany.stage(self.game,target)==4 or t.obj==38 and t.crop:
                                self.game.move_to(target)
                            else:
                                self.game.request("eat",target)
                        elif t.art == LAKE or (object_hit and self.game.freshwater(t)):
                            self.game.request("drink", target)
                        else:
                            self.game.move_to(target)
            elif event.button == 3 and not self.menu and not self.map_open and self.game.state == "play" and pg.Rect(0, 64, 960, 594).collidepoint(pos):
                self.dragging = True
        elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
            self.reel_mouse = None
            self.game.pulling = False
        elif event.type == pg.MOUSEBUTTONUP and event.button == 3:
            self.dragging = False
        elif event.type == pg.MOUSEMOTION and self.dragging:
            scale = min(self.window.get_width() / 1280, self.window.get_height() / 720)
            self.camera[0] -= event.rel[0] / scale / self.zoom
            self.camera[1] -= event.rel[1] / scale / self.zoom


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--save-dir", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--preview", choices=("intro", "play", "evening", "night", "credits"))
    parser.add_argument("--import-save", type=Path)
    args = parser.parse_args()
    app = App(args.save_dir, args.seed)
    if args.import_save:
        from .legacy import import_save
        snapshot(app.save_path, archive=True)
        app.enter_journey(import_save(args.import_save, app.save_path))
    if args.preview:
        app.menu = None
        if args.preview != "intro":
            app.game.finish_intro()
        if args.preview=="evening":
            app.game.state = "play"
            app.game.minute = 850
        else:
            app.game.state = args.preview
        app.camera = list(app.focus_position())
    app.run(args.frames, args.screenshot)


if __name__ == "__main__":
    main()
