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

from . import __version__, chart
from .model import BUILDINGS, C, DATA, Game, MATERIALS, NAMES, RECIPES, project, unproject
from .actionbar import ActionBar
from .journeys import backups, describe, snapshot
from .title import Shore
from .paths import ASSET_ROOT, SAVE_ROOT

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ASSET_ROOT
BG, CARD, GOLD, TEXT, MUTED = (16, 37, 42), (26, 48, 52), (224, 197, 139), (222, 234, 224), (145, 170, 161)
POSES = {"search": 54, "eat": 55, "drink": 56, "chop": 57, "craft": 60,
         "bandage": 60, "fill": 56, "fish": 71, "hunt": 106, "open": 90,
         "light": 97, "feed": 60, "build": 90, "dig": 99, "rest": 62, "destroy": 57}
SOUNDS = {"search": "knistern.wav", "eat": "eat.wav", "drink": "trinken.wav",
          "chop": "faellen.wav", "craft": "knistern.wav", "bandage": "bandage.wav",
          "fill": "fill.wav", "fish": "angel.wav", "hunt": "schleuder.wav",
          "open": "hammer.wav", "light": "knistern.wav", "feed": "knistern.wav",
          "build": "hammer.wav", "dig": "schaufeln.wav", "destroy": "hammer.wav"}
LABELS = {"search": "搜索周围", "eat": "吃东西", "drink": "喝淡水", "fill": "装满水壶",
          "chop": "砍伐树木", "fish": "钓鱼", "hunt": "捕鸟", "open": "砸开补给",
          "light": "点燃篝火", "feed": "添加木材", "build": "继续建造", "rest": "休息片刻",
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
        self.last_beat = -1
        self.step_time = 0
        self.mix = {"音乐": .55, "环境": .68, "动作": .8}
        # SDL quantizes volume to 1/128. Accumulate sub-step changes here
        # so a fade can start from silence even at high frame rates.
        self.ambient_levels = [0.0] * 6
        self.music_level = 0.0
        self.settings_path = Path(folder) / "audio.json"
        if self.settings_path.exists():
            try:
                saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
                self.mix.update({key: max(0, min(1, float(saved[key]))) for key in self.mix})
            except (ValueError, OSError, KeyError, TypeError):
                pass
        if self.enabled:
            for path in (ASSETS / "sounds").iterdir():
                if path.suffix.lower() in (".ogg", ".wav"):
                    self.sounds[path.name] = pg.mixer.Sound(str(path))
            pg.mixer.set_num_channels(12)
            for channel, name in enumerate(("brandung.ogg", "wald.ogg", "rain.ogg", "feuer.ogg", "fluss.ogg", "sturm.ogg")):
                pg.mixer.Channel(channel).play(self.sounds[name], loops=-1)
                pg.mixer.Channel(channel).set_volume(0)
            pg.mixer.music.load(str(ASSETS / "sounds/logo.ogg"))
            pg.mixer.music.set_volume(0)
            pg.mixer.music.play(-1)

    def effect(self, name):
        if self.enabled and name in self.sounds:
            channel = pg.mixer.Channel(8)
            channel.set_volume(.65 * self.mix["动作"])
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
                strength = max(0, 1 - math.hypot(x - cx, y - cy) / 8)
                key = "sea" if tile.art == 1 else "river" if 1 <= tile.obj <= 24 else "trees" if 25 <= tile.obj <= 34 else "fire" if tile.obj == 35 else None
                if key:
                    nearby[key] = max(nearby[key], strength)
        gain = 0 if paused else .5 * self.mix["环境"]
        targets = (nearby["sea"] * .65, nearby["trees"] * .4, .8 if game.weather else 0,
                   nearby["fire"], nearby["river"] * .8, .6 if game.weather == 2 else 0)
        for index, target in enumerate(targets):
            target *= gain
            self.ambient_levels[index] += (target - self.ambient_levels[index]) * min(1, dt * 2)
            pg.mixer.Channel(index).set_volume(self.ambient_levels[index])
        volume = (0 if paused else .08 if game.state == "night" else .3) * self.mix["音乐"]
        self.music_level += (volume - self.music_level) * min(1, dt)
        pg.mixer.music.set_volume(self.music_level)
        job = game.job if not paused else None
        if job is not self.last_job:
            pg.mixer.Channel(6).stop()
            self.last_job, self.last_beat = job, -1
            if job and job.name == "chop":
                pg.mixer.Channel(6).set_volume(.75 * self.mix["动作"])
                pg.mixer.Channel(6).play(self.sounds["faellen.wav"], loops=-1)
        if job and job.name in SOUNDS and job.name != "chop":
            beat = int(job.elapsed / (.8 if job.name == "open" else .67 if job.name == "chop" else 2))
            if beat != self.last_beat:
                self.last_beat = beat
                pg.mixer.Channel(6).set_volume(.5 * self.mix["动作"])
                pg.mixer.Channel(6).play(self.sounds[SOUNDS[job.name]])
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
        pg.mixer.pre_init(44100, -16, 2, 1024)
        pg.init()
        self.window = pg.display.set_mode((1280, 720), pg.RESIZABLE)
        pg.display.set_caption(f"余岸 Stillshore · Python {__version__}")
        pg.display.set_icon(pg.image.load(str(ASSETS / "images/Schiffbruch.ico")))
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
        self.game = Game(seed)
        self.clock = pg.time.Clock()
        self.native_keys = None
        self.processed_keys = set()
        self.shortcut_times = {}
        if sys.platform == "win32" and pg.display.get_driver() == "windows":
            from .keyboard import WindowsKeys
            mapping = {getattr(pg, "K_" + letter): ord(letter.upper()) for letter in "wasdmebicjk"}
            mapping.update({pg.K_ESCAPE: 27, pg.K_F5: 116, pg.K_SPACE: 32, pg.K_UP: 38, pg.K_DOWN: 40, pg.K_LEFT: 37, pg.K_RIGHT: 39})
            self.native_keys = WindowsKeys(pg.display.get_wm_info()["window"], mapping)
        self.running = True
        self.menu = "start"
        self.active_journey = False
        self.backup_paths = []
        self.backup_labels = {}
        self.backup_page = 0
        self.walking = False
        self.tab = "行动"
        self.selected = self.game.position
        self.zoom = 1.5
        self.camera = list(self.focus_position())
        self.buttons = []
        self.hitboxes = []
        self.scroll = 0
        self.fire_scroll = 0
        self.actionbar = ActionBar()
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
        if icon is not None and (sprite := self.assets.sprite(icon)):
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
        # Imported maps can have raised terrain. Check their actual tile polygons.
        for y in range(min(59, round(gy) + 5), max(-1, round(gy) - 4), -1):
            for x in range(min(59, round(gx) + 5), max(-1, round(gx) - 4), -1):
                if not self.game.tile(x, y).seen:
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
        key = id(self.game), self.game.changed, x0, y0, round(self.zoom, 4)
        if key == self.terrain_key:
            return
        self.terrain_key = key
        w = math.ceil((960 / self.zoom + 110) / 10) * 10
        h = math.ceil((594 / self.zoom + 110) / 10) * 10
        if self.terrain.get_size() != (w, h):
            self.terrain = pg.Surface((w, h))
        self.terrain.fill(BG)
        sheet = self.assets.sheets[3]
        for y in range(60):
            for x in range(60):
                t = self.game.tile(x, y)
                if not self.visible_tile(x, y):
                    continue
                sx, sy = t.kind * 54, 176 if t.art == 0 else 0
                if t.art in (1, 2, 3) and t.kind == 0:
                    sx, sy = (t.art - 1) * 54, 132
                origin = (1652 + 28 * (x - y) - x0, 14 * (x + y) - 16 * t.height - y0)
                self.terrain.blit(sheet, origin, (sx, sy, 54, 44))
        self.terrain_origin = x0, y0
        self.scaled_terrain = pg.transform.scale(self.terrain,
            (round(self.terrain.get_width() * self.zoom), round(self.terrain.get_height() * self.zoom)))

    def draw_world(self):
        self.build_terrain()
        self.screen.fill(BG)
        self.screen.set_clip((0, 64, 960, 594))
        self.screen.blit(self.scaled_terrain, tuple(round(v) for v in self.to_screen(*self.terrain_origin)))
        if self.game.state == "play":
            for n, p in enumerate(self.game.route):
                if not self.game.tile(*p).seen:
                    break
                point = tuple(round(v) for v in self.to_screen(*self.game.world_position(*p)))
                pg.draw.circle(self.screen, (47, 69, 53), point, 3)
                pg.draw.circle(self.screen, (255, 231, 165), point, 2 if n < len(self.game.route) - 1 else 3)
        sprites = []
        self.hitboxes = []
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
                if t.cache >= 0:
                    box = pg.Rect(sx - 9 * self.zoom, sy - 12 * self.zoom, 18 * self.zoom, 12 * self.zoom)
                    sprites.append((wy, "cache", box, (x, y)))
                elif t.obj >= 0:
                    meta = DATA["sprites"][t.obj]
                    frame = int(t.phase)
                    if t.obj <= 28 or t.obj in (35, 36, 37):
                        frame = int(self.elapsed * max(1, meta[6]) + (x * 7 + y * 13) * .37)
                    if t.reverse and t.obj <= 24:
                        frame = max(1, meta[5]) - 1 - frame % max(1, meta[5])
                    if t.obj in (29, 38) and not t.unfinished:
                        frame = max(0, meta[5] - 1) if t.crop <= 0 else 0
                    if t.unfinished:
                        stages = (6, 3, 4, 3, 6, 4, 5, 5, 2)[t.obj - 38]
                        stage = min(stages - 1, max(0, int((6 - t.work) * stages / 6)))
                        sprite = self.assets.sprite(t.obj, meta[5] + stage, construction=True)
                    else:
                        sprite = self.assets.sprite(t.obj, frame)
                    if sprite:
                        ox, oy = t.offset or meta[7:9]
                        if t.offset is None and t.obj in (25, 26, 27, 28, 29, 34, 43, 44, 45):
                            # Native saves carry an explicit offset. Newly generated
                            # vegetation needs a root on the tile, not its top left.
                            wx, wy = self.game.world_position(x, y)
                            ox = 27 - (13 if 43 <= t.obj <= 45 else meta[3] / 2)
                            oy = 29 - meta[4] + (5 if t.obj == 29 else 2)
                        px, py = self.to_screen(wx - 27 + ox, wy - 29 + oy)
                        factor = 1
                        if t.obj == 35:
                            stage = min(4, int((800 - t.fuel) / 160))
                            factor = 1 - stage * .12
                            py += sprite.get_height() * (1 - factor) * self.zoom
                        image = pg.transform.scale(sprite, (max(1, round(sprite.get_width() * self.zoom * factor)),
                                                              max(1, round(sprite.get_height() * self.zoom * factor))))
                        sprites.append((wy, image, (round(px), round(py)), (x, y)))
        px, py = self.game.world_position()
        pose = 58
        if self.game.boating:
            pose = self.direction + 30 if self.game.route or self.walking else 105
            if self.game.job and self.game.job.name in ("search", "fish"):
                stage = min(2, int(3 * self.game.job.elapsed / self.game.job.duration))
                pose = (87 if self.game.job.name == "search" else 84) + stage
        elif self.game.job:
            pose = POSES.get(self.game.job.name, 60)
            if self.game.job.name == "build" and self.game.job.product == 38:
                pose = 59
        elif self.game.route or self.walking:
            pose = self.direction
        if self.game.state == "crossing":
            scene = self.game.cinematic
            alpha = min(1, scene["elapsed"] / scene["duration"])
            start, end = scene["start"], scene["end"]
            px, py = self.game.world_position(start[0] + (end[0] - start[0]) * alpha, start[1] + (end[1] - start[1]) * alpha)
            pose = self.direction
            if scene["kind"] == "board":
                canoe = self.assets.sprite(40)
                if canoe:
                    image = pg.transform.scale_by(canoe, self.zoom)
                    bx, by = self.to_screen(*project(*end))
                    sprites.append((project(*end)[1], image, (bx - image.get_width() / 2, by - image.get_height() / 2), None))
        if self.game.state in ("sleep_enter", "sleep_exit"):
            treehouse = self.game.tile(*self.game.position).obj == 45
            duration = 3.2 if treehouse else 1.5
            alpha = min(1, self.game.state_time / duration)
            if self.game.state == "sleep_exit":
                alpha = 1 - alpha
            py -= alpha * (19 if treehouse else 6)
            pose = (91 if self.game.state == "sleep_enter" else 92) if treehouse else 64
        sprite = self.assets.sprite(pose, int(self.elapsed * (7 if pose in (50, 51, 52, 53) else 4)))
        if sprite and self.game.state not in ("rescue_depart", "credits", "intro"):
            sx, sy = self.to_screen(px, py)
            image = pg.transform.scale_by(sprite, self.zoom)
            lift = (7 if self.game.boating and self.game.state != "crossing" else 1) * self.zoom
            sprites.append((self.game.world_position()[1] + 1 if self.game.state in ("sleep_enter", "sleep_exit") else py + .1,
                            image, (round(sx - image.get_width() / 2), round(sy - image.get_height() + lift)), None))
        for _, image, position, tile in sorted(sprites, key=lambda item: item[0]):
            if isinstance(image, str):
                pg.draw.rect(self.screen, (124, 82, 46), position)
                pg.draw.rect(self.screen, GOLD, position, 1)
                pg.draw.line(self.screen, (73, 49, 33), position.midtop, position.midbottom, 2)
                rect = position
            else:
                self.screen.blit(image, position)
                rect = image.get_rect(topleft=position)
            if tile:
                self.hitboxes.append((rect, tile, None if isinstance(image, str) else image))
        if self.selected and self.game.state != "intro" and self.game.tile(*self.selected).seen:
            pg.draw.polygon(self.screen, GOLD, [self.to_screen(*p) for p in self.game.polygon(*self.selected)], 1)
        if self.game.weather:
            for i in range(90 if self.game.weather == 1 else 180):
                x = (i * 137 - self.elapsed * 95) % 960
                y = (i * 79 + self.elapsed * 390) % 594 + 64
                pg.draw.line(self.screen, (116, 152, 165), (x, y), (x - 4, y + 12), 1)
        if self.game.state == "intro":
            from .cinematics import intro_frame
            scene = intro_frame(self.game)
            ship = self.assets.sprite(scene["pose"], scene["frame"]) if scene["ship"] else None
            if ship is not None:
                image = pg.transform.scale_by(ship, self.zoom)
                if scene["flip"]:
                    image = pg.transform.flip(image, True, False)
                image.set_alpha(round(255 * scene["opacity"]))
                sx, sy = self.to_screen(*scene["ship"])
                self.screen.blit(image, (round(sx - image.get_width() / 2), round(sy - image.get_height())))
            if scene["actor"]:
                actor = self.assets.sprite(scene["actor_pose"], int(self.game.state_time * 6))
                if actor:
                    image = pg.transform.scale_by(actor, self.zoom)
                    if scene["flip"]:
                        image = pg.transform.flip(image, True, False)
                    ax, ay = self.to_screen(*scene["actor"])
                    self.screen.blit(image, (round(ax - image.get_width() / 2), round(ay - image.get_height() + 2)))
        if self.game.state.startswith("rescue"):
            ship = self.assets.sprite(100, int(self.elapsed * 10))
            if ship:
                image = pg.transform.scale_by(ship, self.zoom)
                sx, sy = self.to_screen(*self.game.rescue["ship"])
                self.screen.blit(image, (sx - image.get_width() / 2, sy - image.get_height()))
        self.screen.set_clip(None)

    def nearby_target(self, action):
        predicates = {
            "drink": self.game.freshwater,
            "fill": self.game.freshwater,
            "eat": lambda t: t.obj in (29, 38) and t.crop <= 0 and not t.unfinished,
            "chop": lambda t: 25 <= t.obj <= 28,
            "hunt": lambda t: t.obj in (25, 26, 27, 28, 34),
        }
        predicate = predicates.get(action)
        if predicate is None or predicate(self.game.tile(*self.selected)):
            return self.selected
        cx, cy = self.game.position
        candidates = [(x, y) for x in range(max(0, cx - 3), min(60, cx + 4))
                      for y in range(max(0, cy - 3), min(60, cy + 4))
                      if self.game.tile(x, y).seen and predicate(self.game.tile(x, y))]
        return min(candidates, key=lambda p: math.dist(p, self.game.position)) if candidates else self.selected

    def command(self, action, product=-1):
        target = self.nearby_target(action)
        if action == "drink" and product == 180:
            target = self.game.position
        if self.game.request(action, target, product) and action not in ("craft", "rest", "bandage") and product != 180:
            self.selected = target

    def scroll_limit(self):
        if self.tab == "建造":
            return max(0, 85 * (len(BUILDINGS) - 4))
        if self.tab == "制作":
            return max(0, 88 * (len(RECIPES) - 4))
        if self.tab == "背包":
            return max(0, sum(n > 0 for n in self.game.inventory.values()) * 32 + 50 - 355)
        return 0

    def objective(self):
        game = self.game
        if not game.own(C["ROHAXT"]):
            return "搜索树枝和石头，制作石斧"
        if not game.own(C["ROHFERNROHR"]):
            if game.boating:
                return "靠近沉船，按 E 打捞望远镜"
            if any(t.seen and t.obj == 40 and not t.unfinished for col in game.tiles for t in col):
                return "登上独木舟，打捞沉船"
            return "砍树取原木，在海岸造独木舟"
        if game.boating:
            return "选择空旷的海岸，按 E 靠岸"
        if not any(t.obj == 42 and not t.unfinished for col in game.tiles for t in col):
            return "用石头在平地建造求救标记"
        if not any(t.obj == 35 for col in game.tiles for t in col):
            return "点燃篝火，等过往船只看见烟"
        return "保持火堆燃烧，等待救援"

    def draw_mini(self, full=False):
        chart.draw(self, full)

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
            return "沉船 · " + ("可打捞" if self.game.boating else "需乘独木舟")
        if t.obj in (29, 38):
            crop = "浆果丛" if t.obj == 29 else "农田"
            if t.obj == 38 and t.art != 4 and t.crop > 0:
                return "农田 · 缺水，生长暂停"
            return crop + (" · 已成熟" if t.crop <= 0 else f" · 约 {math.ceil(t.crop / (1.4 if self.game.weather else 1))} 秒成熟")
        if self.game.freshwater(t):
            return "淡水" if t.obj != 41 else "水管 · 已通水"
        if t.obj in BUILDINGS:
            return BUILDINGS[t.obj] + (" · 未通水" if t.obj == 41 else "")
        if t.obj == 35:
            return f"篝火 · {t.fire_id}"
        if 25 <= t.obj <= 28 or t.obj == 34:
            return "大树 · 可搭树屋" if t.obj == 34 else "树木"
        return "海面" if t.art == 1 else "沙滩" if t.art == 2 else "坡地" if t.kind else "湿润的空地" if t.art == 4 else "空地"

    def draw_panel(self):
        pg.draw.rect(self.screen, (17, 31, 35), (960, 64, 320, 656))
        pg.draw.rect(self.screen, (15, 30, 33), (0, 0, 1280, 64))
        self.text("余岸", 24, 14, 27, GOLD)
        for i, (label, value) in enumerate((("水分", self.game.water), ("饱食", self.game.food), ("生命", self.game.health))):
            x = 260 + i * 140
            self.text(f"{label}   {int(value)}", x, 13, 14)
            pg.draw.rect(self.screen, CARD, (x, 43, 115, 4))
            tint = (223, 118, 92) if value <= 25 else (220, 180, 108) if value < 45 else (120, 169, 151)
            pg.draw.rect(self.screen, tint, (x, 43, 115 * value / 100, 4))
        minute = int(self.game.minute)
        self.text(f"第 {self.game.day} 天  {6 + minute // 60:02}:{minute % 60:02}  {('晴朗', '下雨', '风暴')[self.game.weather]}", 735, 16, 16, GOLD)
        self.button("菜单 Esc", (1145, 12, 115, 40), lambda: setattr(self, "menu", "pause"))
        self.button("地图 M", (142, 12, 100, 40), self.toggle_map)
        self.draw_mini()
        self.text(f"救援信号  {int(self.game.signal / 3600)}%", 980, 74, 14, GOLD)
        pg.draw.rect(self.screen, CARD, (1102, 83, 155, 4))
        pg.draw.rect(self.screen, GOLD, (1102, 83, int(155 * self.game.signal / 360000), 4))
        fires = sorted([t for col in self.game.tiles for t in col if t.seen and t.obj == 35], key=lambda t: t.fire_id)
        show_fuel = self.game.weather or pg.Rect(972, 95, 304, 52).collidepoint(self.pointer())
        if show_fuel and fires:
            self.fire_scroll = min(self.fire_scroll, max(0, len(fires) - 2))
            names = ("小暖团", "橘子糖", "星星豆", "栗子球", "小太阳", "暖呼呼", "萤火糖", "小火苗", "糯米团", "红豆包", "晚安灯", "棉花糖")
            for i, t in enumerate(fires[self.fire_scroll:self.fire_scroll + 2]):
                seconds = math.ceil(t.fuel / self.game.fire_rate())
                name = names[(t.fire_id - 1) * 7 % len(names)]
                suffix = " 风雨加快" if self.game.weather else ""
                self.text(f"{name}·{t.fire_id}  {seconds//60}:{seconds%60:02}{suffix}", 980, 100 + i * 22, 13)
        else:
            self.text(self.objective(), 980, 99, 14, TEXT)
            if fires:
                self.text(f"篝火 {len(fires)}  · 移来查看剩余时间", 980, 123, 13, MUTED)
        for i, tab in enumerate(("行动", "建造", "背包", "制作")):
            self.button(tab, (978 + i * 72, 153, 66, 42), lambda t=tab: self.set_tab(t), active=tab == self.tab)
        self.screen.set_clip((972, 202, 306, 365))
        limit = self.scroll_limit()
        self.scroll = min(self.scroll, limit)
        if limit:
            pg.draw.rect(self.screen, CARD, (1269, 206, 3, 353))
            thumb = int(353 * 353 / (limit + 353))
            pg.draw.rect(self.screen, (119, 161, 147), (1269, 206 + (353 - thumb) * self.scroll // limit, 3, thumb))
        y = 208 - self.scroll
        t = self.game.tile(*self.selected)
        if self.tab == "行动":
            actions = ["search", "eat", "drink", "rest", "chop", "fish", "hunt", "light", "dig"]
            for i, action in enumerate(actions):
                self.button(LABELS[action], (980 + (i % 2) * 145, y + (i // 2) * 54, 136, 44), lambda a=action: self.command(a))
            self.button("眺望救援", (980, y + 282, 280, 44), self.call_rescue, self.game.signal >= 360000)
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
                y += 85
        elif self.tab == "制作":
            first = self.scroll // 88
            y = 208
            for item, (costs, prerequisite) in list(RECIPES.items())[first:first + 4]:
                owned = self.game.waterskin if item == 180 else self.game.bandages >= 3 if item == 181 else self.game.own(item)
                suffix = ("已满" if item == 181 else "已有") if owned else "需" + NAMES[prerequisite] if prerequisite and not self.game.own(prerequisite) else ""
                self.button(NAMES[item], (980, y, 280, 42), lambda p=item: self.command("craft", p),
                            not owned, icon=item if item < 180 else None)
                if suffix:
                    self.text(suffix, 1163, y + 10, 14, MUTED)
                message = "  ".join(f"{NAMES[i]} {self.game.inventory.get(i, 0)}/{n}" for i, n in costs.items())
                self.text(message, 989, y + 44, 13, MUTED, 267)
                y += 88
        else:
            for item, count in sorted(self.game.inventory.items()):
                if count:
                    if 143 <= item <= 156 and (icon := self.assets.sprite(item)):
                        self.screen.blit(pg.transform.scale_by(icon, 1.4), (987, y + 1))
                    self.text(NAMES.get(item, '物品'), 1022, y, 16)
                    self.text(f"×{count}", 1200, y, 15, GOLD)
                    y += 32
            bottle = f"水壶 {self.game.stored_water}/3" if self.game.waterskin else "还没有水壶"
            self.text(f"{bottle}    绷带 {self.game.bandages}/3", 987, y + 8, 15, GOLD)
        self.screen.set_clip(None)
        if t.unfinished:
            self.text(self.describe_tile(t), 980, 576, 15, GOLD)
            self.text(self.game.shortage(t.remaining) or "材料已备齐，可以继续施工。", 980, 604, 14, TEXT, 278)
        else:
            self.text(self.describe_tile(t) if self.game.state != "intro" else "海上漂流", 980, 576, 15, GOLD)
            self.text("WASD 移动    E 互动    空格回到人物\n右键拖动视角    滚轮缩放", 980, 599, 13, MUTED, 280)
        self.button(f"喝水 K · {self.game.stored_water}/3", (980, 652, 136, 44), lambda: self.command("drink", 180), self.game.stored_water > 0)
        self.button(f"绷带 J · {self.game.bandages}", (1125, 652, 136, 44), lambda: self.command("bandage"), self.game.bandages > 0)
        pg.draw.rect(self.screen, (17, 31, 35), (0, 658, 960, 62))
        contextual = []
        if t.cache >= 0:
            if self.game.own(C["ROHHAMMER"]):
                contextual.append("open")
        if t.obj == 35 and (self.game.own(144) or self.game.inventory.get(143, 0) >= 2):
            contextual.append("feed")
        if t.obj == 46 and not t.unfinished and self.game.own(C["ROHSTREICHHOLZ"]):
            contextual.append("light")
        if t.unfinished:
            contextual.append("build")
        elif (t.obj in BUILDINGS or t.obj == 35) and t.art != 1 and not self.game.boating:
            contextual.append("destroy")
        if t.obj == 40 and not t.unfinished and not self.game.boating:
            contextual.append("board")
        if self.game.boating and t.art not in (1, 3) and t.obj == -1 and t.cache < 0 and any(self.game.tile(*p).art == 1 for p in self.game.neighbors(*self.selected)):
            contextual.append("land")
        if self.game.boating:
            contextual = ["land"] if "land" in contextual else ["search"] if t.obj in (36, 37) else []
        if self.game.freshwater(t) and self.game.waterskin and not self.game.boating:
            contextual.append("fill")
        if self.game.job or self.game.route:
            contextual.insert(0, "stop")
        for entry in self.actionbar.update(contextual if self.game.state == "play" else [], self.frame_dt):
            action = entry.key
            label = "停止行动" if action == "stop" else LABELS[action]
            callback = self.game.cancel if action == "stop" else lambda a=action: self.command(a)
            self.button(label, (entry.x, 670, 136, 38), callback, entry.enabled, entry.opacity)
        if self.game.notice_time:
            width = min(910, self.assets.font(16).size(self.game.notice)[0] + 32)
            height = 62 if width >= 910 else 40
            pg.draw.rect(self.screen, (18, 39, 40), (18, 642 - height, width, height), border_radius=5)
            pg.draw.rect(self.screen, GOLD, (18, 648 - height, 3, height - 12))
            self.text(self.game.notice, 32, 650 - height, 16, GOLD, 880)
        pointer = self.pointer()
        target = self.pick(pointer) if pointer[0] < 960 and 64 < pointer[1] < 658 else None
        if target and self.game.tile(*target).seen and self.game.tile(*target).cache >= 0 and not self.game.own(C["ROHHAMMER"]):
            x, y = min(820, pointer[0] + 14), min(630, pointer[1] + 3)
            pg.draw.rect(self.screen, CARD, (x, y, 126, 23), border_radius=3)
            self.text("需要木石锤敲开", x + 6, y + 3, 13, GOLD)

    def set_tab(self, tab):
        self.tab, self.scroll = tab, 0

    def toggle_map(self):
        if self.game.state != "play":
            return
        self.buttons.clear()
        self.dragging = False
        self.map_open = not self.map_open

    def interact(self):
        t = self.game.tile(*self.selected)
        action = "search"
        if self.game.boating and t.art != 1:
            action = "land"
        elif t.cache >= 0:
            action = "open"
        elif t.unfinished:
            action = "build"
        elif t.obj == 35:
            action = "feed"
        elif t.obj == 46:
            action = "light"
        elif t.obj == 40:
            action = "board"
        elif t.obj in (25, 26, 27, 28):
            action = "chop"
        elif t.obj == 34:
            self.set_tab("建造")
            self.game.notify("这棵大树可以搭建树屋，从梯子开始。")
            return
        elif t.obj in (29, 38):
            action = "eat"
        elif self.game.freshwater(t):
            action = "drink"
        self.command(action)

    def enter_journey(self, game):
        self.game = game
        self.active_journey = True
        self.selected = game.position
        self.camera = list(self.focus_position())
        self.map_open = self.dragging = self.walking = False
        self.autosave_time = self.journal_scroll = self.fire_scroll = 0
        self.actionbar = ActionBar()
        self.buttons.clear()
        self.hitboxes.clear()
        self.chart_cache.clear()
        self.set_tab("行动")
        self.terrain_key = None
        self.save_error = ""
        self.menu = None

    def new_game(self):
        try:
            new = Game()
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
        self.screen.fill(BG)
        self.shore.draw(self.screen, self.elapsed)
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
            self.text("要启程前往另一座岛吗？", 100, 300, 21)
            self.text("当前旅程会自动备份，可从主菜单的「恢复备份」找回。", 100, 344, 16, MUTED)
            self.button("备份并开始新旅程", (100, 402, 285, 48), self.new_game)
            self.button("返回", (100, 467, 285, 48), self.back)
        else:
            if self.menu == "pause":
                self.button("继续旅程", (100, 325, 285, 48), lambda: setattr(self, "menu", None))
                self.button("保存旅程", (100, 390, 285, 48), self.save_game, self.can_save())
            else:
                if self.saved_summary:
                    self.text(self.saved_summary, 100, 282, 14, MUTED)
                has_save = bool(self.saved_summary)
                self.button("继续旅程", (100, 325, 285, 48), self.load_game, has_save, active=has_save)
                self.button("新的旅程", (100, 390, 285, 48), self.ask_new_game if has_save else self.new_game, active=not has_save)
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
        self.text(f"第 {self.game.day} 天", 145, 91, 13, GOLD)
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
        for index, (item, count) in enumerate(self.game.journal.loot.items()):
            x = 781 + index // 5 * 170
            y = 265 + index % 5 * 28
            self.text(f"{NAMES.get(item, '物资')}   +{count}", x, y, 14)
        pg.draw.rect(self.screen, CARD, (145, 480, 990, 100))
        self.text(self.game.journal.closing(self.game), 165, 493, 16, GOLD, 945)
        if self.game.state_time >= 4:
            self.button("睡醒，继续新一天", (780, 595, 350, 40), self.game.morning)

    def call_rescue(self):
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

    def run(self, frames=None, screenshot=None):
        count = 0
        while self.running:
            dt = min(.1, self.clock.tick(60) / 1000)
            self.frame_dt = dt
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
                dx = int(keys[pg.K_d] or keys[pg.K_RIGHT] or pg.K_d in held or pg.K_RIGHT in held) - int(keys[pg.K_a] or keys[pg.K_LEFT] or pg.K_a in held or pg.K_LEFT in held)
                dy = int(keys[pg.K_s] or keys[pg.K_DOWN] or pg.K_s in held or pg.K_DOWN in held) - int(keys[pg.K_w] or keys[pg.K_UP] or pg.K_w in held or pg.K_UP in held)
                self.walking = self.game.keyboard(dx, dy, dt)
                if self.walking:
                    self.selected = self.game.position
                if dx or dy:
                    self.direction = 52 if dx > 0 else 50 if dx < 0 else 53 if dy > 0 else 51
                elif self.game.route:
                    target = project(*self.game.route[0])
                    current = project(self.game.x, self.game.y)
                    vx, vy = target[0] - current[0], target[1] - current[1]
                    self.direction = (52 if vx > 0 else 50) if abs(vx) >= abs(vy) else (53 if vy > 0 else 51)
                was_intro = self.game.state == "intro"
                self.game.update(dt)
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
                if self.walking or self.game.route:
                    wx, wy = self.game.world_position()
                    factor = min(1, dt * 6)
                    self.camera[0] += (wx - self.camera[0]) * factor
                    self.camera[1] += (wy - self.camera[1]) * factor
            self.audio.update(self.game, dt, paused)
            self.buttons = []
            if self.menu:
                self.draw_menu()
            elif self.game.state == "night":
                self.draw_night()
            elif self.game.state in ("credits", "dead"):
                self.screen.fill(BG)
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
        if key == pg.K_ESCAPE:
            self.back()
        elif not self.menu and self.game.state == "play":
            if key == pg.K_m:
                self.toggle_map()
            elif key == pg.K_SPACE:
                self.recenter()
            elif self.map_open:
                return
            elif key == pg.K_e and not self.map_open:
                self.interact()
            elif key in (pg.K_b, pg.K_i, pg.K_c):
                self.set_tab({pg.K_b: "建造", pg.K_i: "背包", pg.K_c: "制作"}[key])
            elif key == pg.K_j:
                self.command("bandage")
            elif key == pg.K_k:
                self.command("drink", 180)
            elif key == pg.K_F5:
                self.save_game()
                self.game.notify(self.save_error)

    def event(self, event):
        if event.type == pg.QUIT:
            self.quit()
        elif event.type == pg.WINDOWFOCUSLOST:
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
                    step = {"建造": 85, "制作": 88}.get(self.tab, 32)
                    self.scroll = max(0, min(self.scroll_limit(), self.scroll - event.y * step))
                    self.buttons.clear()
                else:
                    point = self.pointer()
                    before = self.world_pointer(point)
                    self.zoom = round(min(2.0, max(1.0, self.zoom + event.y * .1)), 1)
                    after = self.world_pointer(point)
                    self.camera = [self.camera[i] + before[i] - after[i] for i in (0, 1)]
        elif event.type == pg.MOUSEBUTTONDOWN:
            pos = self.logical_point(event.pos) if hasattr(event, "pos") else self.pointer()
            if event.button == 1:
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
                    target = None
                    object_hit = False
                    for rect, tile, image in reversed(self.hitboxes):
                        if rect.collidepoint(pos):
                            local = int(pos[0] - rect.x), int(pos[1] - rect.y)
                            if image and image.get_colorkey() and image.get_at(local) == image.get_colorkey():
                                continue
                            target = tile
                            object_hit = True
                            break
                    target = target or self.pick(pos)
                    if target and self.game.tile(*target).seen:
                        self.selected = target
                        t = self.game.tile(*target)
                        if t.unfinished:
                            self.command("build")
                        elif object_hit and t.obj in (29, 38):
                            self.game.request("eat", target)
                        elif object_hit and self.game.freshwater(t):
                            self.game.request("drink", target)
                        else:
                            self.game.move_to(target)
            elif event.button == 3 and not self.menu and not self.map_open and self.game.state == "play" and pg.Rect(0, 64, 960, 594).collidepoint(pos):
                self.dragging = True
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
    parser.add_argument("--preview", choices=("intro", "play", "night", "credits"))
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
        app.game.state = args.preview
        app.camera = list(app.focus_position())
    app.run(args.frames, args.screenshot)


if __name__ == "__main__":
    main()
