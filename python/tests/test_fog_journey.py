"""Exercise real exploration and arrival with fog enabled throughout."""
from pathlib import Path
import math
import tempfile
import unittest
import pygame as pg

from stillshore.app import App
from stillshore.cinematics import intro_frame
from stillshore.model import Game


def discovered(game):
    return {(x, y) for x in range(60) for y in range(60) if game.tile(x, y).seen}


class FogJourneyTests(unittest.TestCase):
    def restore(self, game):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'journey.json'
            game.save(path)
            return Game.load(path)

    def test_intro_reveals_only_traveled_3x3_and_never_hides_it(self):
        for seed in (0, 1, 3, 8, 42, 91):
            game = Game(seed)
            app = App.__new__(App)
            app.game = game
            explorer = intro_frame(game)['explorer']
            expected = {(x, y) for x in range(round(explorer[0]) - 1, round(explorer[0]) + 2)
                        for y in range(round(explorer[1]) - 1, round(explorer[1]) + 2)}
            self.assertEqual(discovered(game), expected)
            previous = discovered(game)
            while game.state == 'intro':
                game.update(.05)
                current = discovered(game)
                if game.state == 'intro':
                    explorer = intro_frame(game)['explorer']
                    expected |= {(x, y) for x in range(round(explorer[0]) - 1, round(explorer[0]) + 2)
                                 for y in range(round(explorer[1]) - 1, round(explorer[1]) + 2)
                                 if 0 <= x < 60 and 0 <= y < 60}
                else:
                    x, y = game.position
                    expected |= {(a, b) for a in range(x - 1, x + 2) for b in range(y - 1, y + 2)}
                self.assertLessEqual(previous, current)
                self.assertEqual(current, expected)
                self.assertEqual({(x, y) for x in range(60) for y in range(60)
                                  if app.visible_tile(x, y)}, current)
                previous = current
            self.assertGreater(len(previous), 9)
            game.update(.1)
            self.assertEqual(previous, discovered(game))

    def test_skipping_and_resuming_keep_same_discovered_trail(self):
        watched = Game(42)
        resumed = Game(42)
        for _ in range(37):
            resumed.update(.1)
        resumed = self.restore(resumed)
        for game in (watched, resumed):
            while game.state == 'intro':
                game.update(.1)
        skipped = Game(42)
        skipped.finish_intro()
        self.assertEqual(discovered(watched), discovered(resumed))
        self.assertEqual(discovered(watched), discovered(skipped))
        self.assertEqual(watched.position, resumed.position)
        self.assertEqual(watched.position, skipped.position)
        self.assertEqual(watched.minute, 0)

    def maze(self, boating=False):
        game = Game(1)
        game.finish_intro()
        game.x, game.y = 30., 30.
        game.boating = boating
        for column in game.tiles:
            for tile in column:
                tile.art, tile.kind, tile.height, tile.obj, tile.cache, tile.seen = 1, 0, 0, 0, -1, False
        for x in range(28, 33):
            for y in range(28, 33):
                tile = game.tile(x, y)
                tile.art, tile.obj = (1, 0) if boating else (0, -1)
        for p in ((31, 30), (30, 31)):
            if boating:
                game.tile(*p).obj = 36
            else:
                game.tile(*p).cache = 0
        game.reveal(1, record=False)
        return game

    def test_click_visible_empty_ground_reaches_it_via_fog_without_teleport(self):
        for boating in (False, True):
            game = self.maze(boating)
            target = (31, 31)
            self.assertTrue(game.tile(*target).seen)
            before = discovered(game)
            app = App.__new__(App)
            app.game, app.selected = game, game.position
            app.camera, app.zoom = list(game.world_position()), 1.5
            app.menu, app.map_open, app.buttons, app.hitboxes = None, False, [], []
            point = app.to_screen(*game.world_position(*target))
            app.pointer = lambda: point
            app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
            self.assertEqual(app.selected, target)
            self.assertTrue(game.route)
            self.assertTrue(any(not game.tile(*p).seen for p in game.route))
            self.assertEqual(before, discovered(game))
            game = self.restore(game)
            previous_position = game.world_position()
            for _ in range(1200):
                game.update(.05)
                self.assertTrue(game.walkable(*game.position))
                self.assertLessEqual(math.dist(previous_position, game.world_position()), 2.401)
                previous_position = game.world_position()
                current = discovered(game)
                self.assertLessEqual(before, current)
                before = current
                if not game.route:
                    break
            self.assertEqual(game.position, target)
            self.assertIsNone(game.job)
            if boating:
                self.assertEqual(game.tile(31, 30).obj, 36)
            else:
                self.assertEqual(game.tile(31, 30).cache, 0)
            self.assertGreater(len(discovered(game)), 9)

    def test_completely_unknown_destination_cannot_be_commanded(self):
        game = self.maze()
        game.move_to((32, 32))
        self.assertFalse(game.route)
        self.assertIsNone(game.path((32, 32)))
        self.assertFalse(game.request('search', (32, 32)))

    def test_real_seed_visible_goal_that_previously_failed(self):
        # Keep the actual P6 seed-1 shoreline and obstacles in this fixture.
        # New island generators assign a different coastline to the same seed.
        game = Game(1)
        game.finish_intro()
        game.x, game.y = 8., 34.
        for col in game.tiles:
            for tile in col:
                tile.art, tile.obj, tile.seen, tile.cache = 1, 0, False, -1
        for y, row in enumerate(("o...", "o.T.", "o.T.", "o.T.", "oT..", "~o.."), 30):
            for x, cell in enumerate(row, 8):
                if cell == "~":
                    continue
                t = game.tile(x, y)
                t.art, t.obj = (2 if cell == "o" else 0), (25 if cell == "T" else -1)
                t.kind = 2 if (x == 9 and y < 34) or (x, y) == (10, 35) else 0
                t.kind = {(9, 34): 7, (10, 34): 12}.get((x, y), t.kind)
                t.height = int(not t.kind and t.art == 0)
        game.reveal(1, record=False)
        target = (9, 35)
        self.assertTrue(game.walkable(*target))
        game.move_to(target)
        self.assertTrue(game.route)
        # What used to be a 14-step detour now goes directly through the
        # tree cell, with no need to route through fog.
        self.assertEqual(game.route, [(9, 34), (9, 35)])
        self.assertTrue(all(game.tile(*p).seen for p in game.route))
        for _ in range(1000):
            game.update(.05)
            if not game.route:
                break
        self.assertEqual(game.position, target)
