"""Ground beside a berry sprite must remain a movement command."""
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import unittest
import pygame as pg
from stillshore.app import App
from stillshore.model import Game


class PointerTests(unittest.TestCase):
    def make_app(self):
        app = App.__new__(App)
        app.game = Game(42)
        app.game.finish_intro()
        x, y = app.game.position
        tile = app.game.tile(x, y)
        tile.obj, tile.kind, tile.height, tile.crop = 29, 0, 0, 0
        app.camera = list(app.game.world_position())
        app.zoom = 1.5
        app.menu, app.map_open, app.buttons, app.hitboxes = None, False, [], []
        app.selected = app.game.position
        app.pointer = lambda: (480, 360)
        return app

    def test_ground_on_berry_tile_does_not_eat(self):
        app = self.make_app()
        app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
        self.assertIsNone(app.game.job)
        self.assertIsNone(app.game.queued)

    def test_actual_sprite_click_starts_eating(self):
        app = self.make_app()
        image = pg.Surface((20, 20))
        app.hitboxes = [(pg.Rect(470, 350, 20, 20), app.game.position, image)]
        app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
        self.assertEqual(app.game.job.name, "eat")


if __name__ == "__main__":
    unittest.main()
