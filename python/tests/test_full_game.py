"""Terrain topology, cinematic persistence, and UI input regressions."""
from collections import deque
import json
import math
from pathlib import Path
import tempfile
import unittest

from stillshore.actionbar import ActionBar
from stillshore.cinematics import start_rescue
from stillshore.model import C, Game, Job, project


class FullGameTests(unittest.TestCase):
    def restore(self, game):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "save.json"
            game.save(path)
            return Game.load(path)

    def test_shared_vertex_heights_and_connected_river(self):
        for seed in range(60):
            game = Game(seed)
            self.assertGreaterEqual(len(game.river), 10)
            self.assertEqual(max(t.height for c in game.tiles for t in c), 3)
            for a, b in zip(game.river, game.river[1:]):
                self.assertEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)
            for x in range(59):
                for y in range(59):
                    a = game.polygon(x, y)
                    right = game.polygon(x + 1, y)
                    below = game.polygon(x, y + 1)
                    self.assertLessEqual(abs(a[2][1] - right[1][1]), 1)
                    self.assertLessEqual(abs(a[3][1] - right[0][1]), 1)
                    self.assertLessEqual(abs(a[0][1] - below[1][1]), 1)
                    self.assertLessEqual(abs(a[3][1] - below[2][1]), 1)

    def test_rescue_saves_every_phase_and_finishes_without_jumps(self):
        game = Game(42)
        game.finish_intro()
        for column in game.tiles:
            for tile in column:
                tile.seen = True
        game.signal = 360000
        self.assertTrue(start_rescue(game))
        phases = set()
        previous = list(game.rescue["ship"])
        for _ in range(15000):
            state = game.state
            if state not in phases:
                phases.add(state)
                game = self.restore(game)
            game.update(.05)
            self.assertLessEqual(math.dist(previous, game.rescue["ship"]), 3.751)
            previous = list(game.rescue["ship"])
            if game.state == "credits":
                break
        self.assertEqual(game.state, "credits")
        self.assertTrue({"rescue_walk", "rescue_approach", "rescue_board", "rescue_depart"} <= phases)

    def test_boat_crossing_roundtrip_and_save(self):
        game = Game(9)
        game.finish_intro()
        land = game.position
        sea = next(p for p in game.neighbors(*land) if game.tile(*p).art == 1)
        game.tile(*sea).seen = True
        game.tile(*sea).obj = 0
        game.tile(*land).obj = 40
        self.assertTrue(game.request("board", land))
        for _ in range(30):
            game.update(.1)
        self.assertTrue(game.boating)
        self.assertEqual(game.position, sea)
        self.assertTrue(game.request("land", land))
        for _ in range(20):
            game.update(.1)
            if game.state=="crossing":
                break
        self.assertEqual(game.state, "crossing")
        game = self.restore(game)
        for _ in range(20):
            game.update(.1)
        self.assertFalse(game.boating)
        self.assertEqual(game.position, land)
        self.assertEqual(game.tile(*sea).obj, 40)

    def test_pipes_connect_and_disconnect_farm_water(self):
        game = Game(4)
        for x in range(25, 33):
            t = game.tile(x, 30)
            t.kind, t.height, t.art, t.obj, t.seen = 0, 0, 0, -1, True
        game.tile(25, 30).obj = 5
        for x in range(26, 30):
            game.tile(x, 30).obj = 41
        game.irrigate()
        self.assertEqual(game.tile(29, 30).phase, 1)
        self.assertEqual(game.tile(30, 30).art, 4)
        game.tile(27, 30).obj = -1
        game.irrigate()
        self.assertEqual(game.tile(29, 30).phase, 0)
        self.assertEqual(game.tile(30, 30).art, 0)

    def test_treehouse_stages_and_sleep_entry_restore(self):
        game = Game(2)
        game.finish_intro()
        for x in range(27, 34):
            for y in range(27, 34):
                t = game.tile(x, y)
                t.kind, t.height, t.art, t.obj, t.cache, t.seen = 0, 0, 0, -1, -1, True
        game.x, game.y = 30, 30
        game.tile(31, 30).obj = 34
        trunk = game.trunk_bounds(31, 30)
        self.assertIsNotNone(trunk)
        game.inventory = {143: 50, 144: 50, 147: 50, C["ROHHAMMER"]: 1}
        for product in (43, 44, 45):
            self.assertTrue(game.request("build", (31, 30), product))
            for _ in range(300):
                game.update(.1)
                if not game.route and not game.job and not game.queued:
                    break
            self.assertEqual(game.tile(31, 30).obj, product)
            self.assertEqual(game.trunk_bounds(31, 30), trunk)
            self.assertFalse(game.tile(31, 30).unfinished)
        game.minute = 900
        for _ in range(150):
            game.update(.1)
            if game.state == "sleep_enter":
                break
        self.assertEqual(game.state, "sleep_enter")
        game = self.restore(game)
        for _ in range(35):
            game.update(.1)
        self.assertEqual(game.state, "night")
        game.morning()
        self.assertEqual(game.state, "sleep_exit")

    def test_fading_controls_do_not_click_or_pack_early(self):
        bar = ActionBar()
        for _ in range(20):
            bar.update(["stop", "feed"], .02)
        self.assertTrue(all(e.enabled for e in bar.entries))
        old_x = bar.entries[1].x
        bar.update(["feed"], .02)
        self.assertFalse(bar.entries[0].enabled)
        self.assertEqual(bar.entries[1].x, old_x)
        for _ in range(40):
            bar.update(["feed"], .02)
        self.assertEqual([e.key for e in bar.entries], ["feed"])
        self.assertEqual(bar.entries[0].x, 18)
        self.assertTrue(bar.entries[0].enabled)

    def test_day_end_waits_for_work_and_narrates_actual_completion(self):
        game = Game(7)
        game.finish_intro()
        game.minute = 899
        game.inventory = {143: 3, 145: 3}
        self.assertTrue(game.request("craft", product=C["ROHAXT"]))
        duration = game.job.duration
        for _ in range(50):
            game.update(.1)
        self.assertFalse(game.own(C["ROHAXT"]))
        self.assertEqual(game.state,"play")
        for _ in range(math.ceil((duration-5+2)*10)):
            game.update(.1)
        self.assertTrue(game.own(C["ROHAXT"]))
        self.assertIn(game.state, ("night", "sleep_enter"))
        self.assertIn("石斧", "".join(game.journal.summary(game)))

    def test_corrupt_save_is_rejected_before_replacing_progress(self):
        game = Game(3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "good.json"
            game.save(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["tiles"][0][0]["phase"] = float("nan")
            bad = Path(folder) / "bad.json"
            bad.write_text(json.dumps(data), encoding="utf-8")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                Game.load(bad)
            self.assertEqual(path.read_bytes(), before)

    def test_imported_night_does_not_charge_health_twice(self):
        game = Game(8)
        game.health, game.night_health_applied, game.state = 62, True, "night"
        game = self.restore(game)
        game.morning()
        self.assertEqual(game.health, 62)

    def test_native_keyboard_preserves_focus_and_short_press(self):
        from stillshore.keyboard import WindowsKeys
        class Api:
            foreground = 123
            value = 0
            def GetForegroundWindow(self):
                return self.foreground
            def GetAsyncKeyState(self, code):
                value = self.value
                self.value &= ~1
                return value
        keyboard = WindowsKeys.__new__(WindowsKeys)
        keyboard.api, keyboard.window, keyboard.mapping = Api(), 123, {10: 87}
        keyboard.held, keyboard.active = set(), False
        keyboard.poll()
        keyboard.api.value = 1
        pressed, held = keyboard.poll()
        self.assertEqual(pressed, {10})
        self.assertEqual(held, set())
        keyboard.api.foreground, keyboard.api.value = 456, 0x8001
        self.assertEqual(keyboard.poll(), (set(), set()))


if __name__ == "__main__":
    unittest.main()
