"""Height, projection, fog and map controls on the original 2D island."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from stillshore import chart, relief
from stillshore.app import App
from stillshore.model import Game, CORNER_RISE, project


class ElevationTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(42)
        self.game.finish_intro()

    def test_slope_corners_motion_and_readout_agree(self):
        game = self.game
        tile = game.tile(30, 30)
        tile.height = 1
        for kind, corners in enumerate(CORNER_RISE):
            tile.kind = kind
            self.assertAlmostEqual(game.elevation(30, 30), 1 + sum(corners) / 4)
            for i, (u, v) in enumerate(((-.5, .5), (-.5, -.5), (.5, -.5), (.5, .5))):
                self.assertEqual(game.elevation(30+u, 30+v), 1 + corners[i])
                self.assertEqual(game.world_position(30+u, 30+v), game.polygon(30, 30)[i])
        tile.kind = 2
        game.x, game.y = 29.8, 30.
        for got, expected in zip(game.world_position(), project(29.8, 30., 1.3)):
            self.assertAlmostEqual(got, expected)
        self.assertEqual(relief.target_metres(game, game.position), 13)
        self.assertEqual(relief.relative(game, game.position), "与脚下同高")
        self.assertEqual(relief.height_range(tile), "10–20 米")

    def test_contours_join_neighboring_slopes(self):
        game = self.game
        seen = set()
        for x in range(59):
            for y in range(59):
                kind = game.tile(x, y).kind
                if not kind:
                    continue
                points = game.polygon(x, y)
                ends = relief.section(points, kind, .5)
                self.assertEqual(len(ends), 2)
                for pos, edge in (((x+1, y), (2, 3)), ((x, y+1), (3, 0))):
                    midpoint = relief.blend(*(points[i] for i in edge), .5)
                    if midpoint in ends:
                        neighbor = game.tile(*pos)
                        self.assertIn(midpoint, relief.section(game.polygon(*pos), neighbor.kind, .5))
                        seen.update((kind, neighbor.kind))
        self.assertEqual(seen, set(range(1, 13)))

    def test_slopes_and_tall_legacy_ground_remain_clickable(self):
        app = App.__new__(App)
        app.game, app.camera = self.game, [1471.2, 832.8]
        for column in self.game.tiles:
            for t in column:
                t.seen = True
        for zoom in (1., 1.3, 1.7, 2.):
            app.zoom = zoom
            for x in range(60):
                for y in range(60):
                    center = self.game.world_position(x, y)
                    cursor = tuple(round(v) for v in app.to_screen(*center))
                    self.assertEqual(app.pick(cursor), (x, y), (zoom, x, y))
        self.game.tile(55, 55).height = 20
        self.assertEqual(app.pick(app.to_screen(*self.game.world_position(55, 55))), (55, 55))

    def test_maps_do_not_reveal_hidden_features(self):
        game = self.game
        hidden = game.tile(30, 30)
        self.assertFalse(hidden.seen)

        def pixels():
            for full, contours in ((False, False), (True, False), (True, True)):
                layer, _ = chart.terrain_layer(game, full, contours)
                yield pg.image.tobytes(layer, "RGBA")

        before = list(pixels())
        hidden.kind, hidden.height, hidden.obj, hidden.cache = 2, 19, 7, 0
        self.assertTrue(all(a == b for a, b in zip(before, pixels())))
        self.assertEqual(chart.spot_heights(game), [])

    def test_route_profile_ends_at_fog(self):
        game = self.game
        game.x, game.y = 30, 30
        for x, height in enumerate((1, 2, 1, 0, 3), 30):
            t = game.tile(x, 30)
            t.height, t.kind, t.seen = height, 0, x != 33
        game.route = [(x, 30) for x in range(31, 35)]
        self.assertEqual(list(game.known_route()), game.route[:2])
        self.assertEqual(relief.route_profile(game), [(0., 10), (1., 20), (2., 10)])
        self.assertFalse(game.tile(33, 30).seen)

    def test_map_height_labels_are_on_explored_plateaus(self):
        for column in self.game.tiles:
            for tile in column:
                tile.seen = True
        spots = chart.spot_heights(self.game)
        self.assertEqual({h for _, _, h in spots}, {1, 2, 3})
        for x, y, h in spots:
            t = self.game.tile(*chart.location((x, y), True))
            self.assertTrue(t.seen and not t.kind and t.height == h)
            self.assertFalse(chart.landmark(t) or 1 <= t.obj <= 24)

    def test_height_controls_are_view_only(self):
        with tempfile.TemporaryDirectory() as folder:
            app = App(folder, 42)
            self.addCleanup(pg.quit)
            app.enter_journey(self.game)
            before, after = [Path(folder) / name for name in ("before.json", "after.json")]
            self.game.save(before)
            app.pointer = lambda: (855, 45)
            app.draw_world()
            app.draw_panel()
            old_key = app.terrain_key
            app.shortcut(pg.K_h)
            app.build_terrain()
            self.assertTrue(app.contours)
            self.assertNotEqual(old_key, app.terrain_key)
            app.toggle_map()
            app.draw_chart()
            app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
            self.assertTrue(app.map_open)
            self.assertFalse(app.contours)
            self.game.save(after)
            self.assertEqual(before.read_bytes(), after.read_bytes())
