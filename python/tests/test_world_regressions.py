"""Player-reported map, arrival, movement and screen alignment regressions."""
from collections import deque
import math
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg

from stillshore.app import App
from stillshore.cinematics import intro_frame
from stillshore.model import Game, project, unproject


class WorldRegressionTests(unittest.TestCase):
    def test_different_seeds_change_coast_not_only_vegetation(self):
        masks, shores, areas = [], set(), []
        for seed in range(20):
            game = Game(seed)
            mask = {(x, y) for x in range(60) for y in range(60)
                    if game.tile(x, y).art != 1}
            masks.append(mask)
            shores.add((game.position[0] // 15, game.position[1] // 15))
            areas.append(len(mask))
        self.assertGreater(max(areas) - min(areas), 300)
        self.assertGreater(len(shores), 6)
        self.assertGreater(sum(len(a ^ b) for a, b in zip(masks, masks[1:])) / 19, 300)
        repeat = Game(3)
        self.assertEqual(masks[3], {(x, y) for x in range(60) for y in range(60)
                                   if repeat.tile(x, y).art != 1})

    def test_open_ground_and_resource_access_are_connected(self):
        for seed in range(30):
            game = Game(seed)
            for column in game.tiles:
                for tile in column:
                    tile.seen = True
            queue = deque([game.position])
            reached = set(queue)
            while queue:
                for n in game.neighbors(*queue.popleft()):
                    if n not in reached and game.walkable(*n):
                        reached.add(n)
                        queue.append(n)
            expected = {(x, y) for x in range(60) for y in range(60) if game.walkable(x, y)}
            self.assertEqual(reached, expected, seed)
            self.assertTrue(any(1 <= game.tile(*p).obj <= 24 for p in reached), seed)
            self.assertTrue(any(game.tile(*p).obj == 29 for p in reached), seed)
            for x in range(60):
                for y in range(60):
                    if game.tile(x, y).cache >= 0:
                        self.assertTrue(any(p in reached for p in game.neighbors(x, y)), seed)

    def test_click_enters_tree_cell_but_only_approaches_crate(self):
        game = Game(4)
        game.state = "play"
        for x in range(28, 34):
            for y in range(28, 34):
                tile = game.tile(x, y)
                tile.art, tile.obj, tile.cache, tile.seen = 0, -1, -1, True
        game.x, game.y = 29, 30
        for obj, cache in ((25, -1), (34, -1), (-1, 0)):
            tile = game.tile(32, 30)
            tile.obj, tile.cache = obj, cache
            game.move_to((32, 30))
            self.assertTrue(game.route)
            self.assertEqual((32, 30) in game.route, cache < 0)
            for _ in range(80):
                game.update(.1)
            self.assertEqual(abs(game.x - 32) + abs(game.y - 30), 1 if cache >= 0 else 0)
            self.assertIsNone(game.job)
            self.assertEqual(game.walkable(32, 30), cache < 0)
            self.assertEqual(tile.obj, obj)
            game.x, game.y = 29, 30

    def test_intro_stays_on_sea_then_ends_at_real_landing(self):
        for seed in range(12):
            game = Game(seed)
            landing = game.position
            previous_ship = None
            previous_actor = None
            frames = set()
            for step in range(161):
                game.state_time = step * .05
                scene = intro_frame(game)
                if scene["ship"]:
                    x, y = unproject(*scene["ship"])
                    self.assertEqual(game.tile(round(x), round(y)).art, 1)
                    if previous_ship:
                        self.assertLessEqual(math.dist(scene["ship"], previous_ship), 3.14)
                    previous_ship = scene["ship"]
                    if scene["pose"] == 101:
                        frames.add(scene["frame"])
                if scene["actor"]:
                    if previous_actor:
                        self.assertLessEqual(math.dist(scene["actor"], previous_actor), .7)
                    previous_actor = scene["actor"]
            self.assertEqual(frames, set(range(6)))
            self.assertEqual(scene["actor"], game.world_position(*landing))
            self.assertEqual(game.position, landing)
            self.assertEqual(sum(t.seen for c in game.tiles for t in c), 9)
        with tempfile.TemporaryDirectory() as directory:
            game.state_time = 4.2
            before = intro_frame(game)
            path = Path(directory) / "save.json"
            game.save(path)
            self.assertEqual(before, intro_frame(Game.load(path)))

    def test_ground_pixels_picking_and_outline_share_transform(self):
        app = App.__new__(App)
        app.game = Game(42)
        app.game.state = "play"
        app.game.state_time = 1
        app.game.x, app.game.y = 30., 30.
        for column in app.game.tiles:
            for tile in column:
                tile.seen, tile.obj, tile.cache = False, -1, -1
        for x in range(28, 33):
            for y in range(28, 33):
                tile = app.game.tile(x, y)
                tile.seen, tile.kind, tile.height, tile.art = True, 0, 0, 0
        sheet = pg.Surface((702, 220))
        sheet.fill((255, 0, 255))
        sheet.set_colorkey((255, 0, 255))
        pg.draw.polygon(sheet, (31, 90, 42),
                        [(-1, 176 + 29), (26, 176 + 15), (54, 176 + 30), (27, 176 + 44)])
        # A single source pixel at the tile's actual projected center.
        sheet.set_at((27, 176 + 29), (255, 0, 0))
        app.assets = type("Assets", (), {"sheets": {3: sheet}, "sprite": lambda *args: None})()
        # The new actor draws independently from the legacy sprite sheet.
        # Isolate the ground here so the hat cannot cover our one-pixel probe.
        app.draw_traveller = lambda sprites: None
        app.terrain = pg.Surface((3360, 1740))
        app.terrain_key = None
        app.screen = pg.Surface((1280, 720))
        app.selected, app.walking, app.direction, app.elapsed = None, False, 53, 0
        wx, wy = project(30, 30)
        app.camera = [wx + .37, wy - .61]
        for zoom in (1., 1.1, 1.5, 1.9, 2.):
            app.zoom = zoom
            app.draw_world()
            for x in range(29, 32):
                for y in range(29, 32):
                    sx, sy = app.to_screen(*project(x, y))
                    self.assertEqual(app.pick((sx, sy)), (x, y))
                    colors = [app.screen.get_at((round(sx) + dx, round(sy) + dy))[:3]
                              for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
                    self.assertIn((255, 0, 0), colors, (zoom, x, y))
                    corners = [app.to_screen(*p) for p in app.game.polygon(x, y)]
                    cx = sum(p[0] for p in corners) / 4
                    cy = sum(p[1] for p in corners) / 4
                    self.assertLess(math.dist((sx, sy), (cx, cy)), zoom)
