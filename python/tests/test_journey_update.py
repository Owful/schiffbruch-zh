"""Progress, controls, exploration and survival regressions in real game states."""
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg
from stillshore import chart
from stillshore.app import App
from stillshore.journeys import backups
from stillshore.model import C, Game, Tile


def settle(game):
    for _ in range(500):
        game.update(.05)
        if not (game.route or game.job or game.queued or game.state == "crossing"):
            return
    raise AssertionError("Action did not complete")


class JourneyUpdate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.app = App(cls.folder.name, 42)

    @classmethod
    def tearDownClass(cls):
        pg.quit()
        cls.folder.cleanup()

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.app.save_dir = Path(scratch.name)
        self.app.save_path = self.app.save_dir / "journey.json"
        self.game = g = Game(42)
        g.finish_intro()
        g.x = g.y = 30
        for x in range(26, 35):
            for y in range(26, 35):
                g.tiles[x][y] = Tile(art=0, obj=-1, seen=True)
        self.app.enter_journey(g)
        self.app.shortcut_times.clear()
        self.app.processed_keys.clear()

    def test_title_cancel_and_close_never_write_the_placeholder_island(self):
        a = self.app
        self.game.day = 7
        a.return_to_title()
        before = a.save_path.read_bytes()
        a.game = Game(10)
        a.ask_new_game()
        a.back()
        a.back()
        self.assertEqual(a.menu, "start")
        a.ask_new_game()
        a.quit()
        self.assertEqual(before, a.save_path.read_bytes())
        self.assertEqual(Game.load(a.save_path).day, 7)
        a.running = True

    def test_new_game_and_recovery_protect_both_journeys(self):
        a = self.app
        self.game.day = 7
        self.game.inventory[143] = 16
        a.new_game()
        second = a.game.seed
        a.return_to_title()
        a.show_backups()
        backup = next(p for p in a.backup_paths if Game.load(p).day == 7)
        a.restore_backup(backup)
        self.assertEqual(a.game.inventory[143], 16)
        self.assertEqual(Game.load(a.save_path).day, 7)
        self.assertIn(second, [Game.load(p).seed for p in backups(a.save_dir)])

    def test_save_failure_keeps_active_session_and_old_file(self):
        a = self.app
        self.assertTrue(a.save_game())
        before = a.save_path.read_bytes()
        self.game.day = 4
        with patch.object(Game, "save", side_effect=OSError("磁盘空间不足")):
            a.quit()
        self.assertTrue(a.running)
        self.assertEqual(a.menu, "pause")
        self.assertEqual(a.game.day, 4)
        self.assertEqual(a.save_path.read_bytes(), before)

    def test_bad_backup_cannot_replace_current_journey(self):
        a = self.app
        a.save_game()
        old = a.save_path.read_bytes()
        broken = a.save_dir / "journey-backup-9.json"
        data = json.loads(old)
        data.update(state="crossing", cinematic={"duration": 0})
        broken.write_text(json.dumps(data), encoding="utf-8")
        a.restore_backup(broken)
        self.assertEqual(a.save_path.read_bytes(), old)
        self.assertIn("无法恢复", a.save_error)

    def test_terminal_states_keep_last_playable_checkpoint(self):
        a, g = self.app, self.game
        g.day = 5
        self.assertTrue(a.save_game())
        before = a.save_path.read_bytes()
        for state in ("dying", "dead", "credits"):
            a.enter_journey(g)
            g.state = state
            self.assertFalse(a.save_game())
            a.return_to_title()
            self.assertIn("第 5 天", a.saved_summary)
            self.assertEqual(a.save_path.read_bytes(), before)
            self.assertEqual(Game.load(a.save_path).state, "play")

    def test_broken_or_discontinuous_backups_cannot_replace_save(self):
        a, g = self.app, self.game
        g.save(a.save_path)
        before = a.save_path.read_bytes()
        bad = a.save_dir / "journey-backup-7.json"
        bad.write_text("{", encoding="utf-8")
        a.restore_backup(bad)
        self.assertIn("旅程文件已损坏", a.save_error)
        g.route = [(33, 33)]
        g.save(bad)
        a.restore_backup(bad)
        self.assertIn("路线不连续", a.save_error)
        self.assertEqual(a.save_path.read_bytes(), before)

    def test_early_python_save_recovers_wreck_from_its_own_tiles(self):
        save = self.app.save_path
        game = Game(42)
        game.finish_intro()
        game.save(save)
        data = json.loads(save.read_bytes())
        wreck = data.pop("intro_wreck")
        data.pop("river")
        save.write_text(json.dumps(data), encoding="utf-8")
        with patch.object(Game, "_generate", side_effect=AssertionError("Must retain original map")):
            old = Game.load(save)
            old.save(save)
            new = Game.load(save)
        self.assertEqual(new.intro_wreck, wreck)
        self.assertEqual(new.position, game.position)
        self.assertEqual(new.tiles, old.tiles)
        self.assertEqual(new.rng.getstate(), game.rng.getstate())

    def test_crossing_a_tile_reveals_the_next_step_before_center(self):
        g = self.game
        g.tile(32, 30).seen = False
        g.move_to((31, 30))
        for _ in range(5):
            g.update(.1)
        self.assertEqual(g.position, (31, 30))
        self.assertLess(g.x, 31)
        self.assertTrue(g.tile(32, 30).seen)
        g.move_to((32, 30))
        settle(g)
        self.assertEqual(g.position, (32, 30))

    def test_moored_canoe_is_not_empty_water(self):
        g = self.game
        g.boating = True
        g.tiles[30][30] = Tile(art=1, obj=0, seen=True)
        g.tiles[31][30] = Tile(art=1, obj=40, seen=True)
        self.assertFalse(g.walkable(31, 30))
        self.assertIsNone(g.path((31, 30)))

    def test_music_and_surf_fade_back_in_at_120_fps(self):
        audio, g = self.app.audio, self.game
        if not audio.enabled:
            self.skipTest("No mixer available")
        g.tiles[29][30] = Tile(art=1, obj=0, seen=True)
        for _ in range(600):
            audio.update(g, 1 / 120, True)
        self.assertEqual(max(pg.mixer.Channel(i).get_volume() for i in (10,11)), 0)
        for _ in range(600):
            audio.update(g, 1 / 120, False)
        self.assertGreater(max(pg.mixer.Channel(i).get_volume() for i in (10,11)), .14)
        self.assertGreater(pg.mixer.Channel(0).get_volume(), .15)
        g.state = "night"
        for _ in range(600):
            audio.update(g, 1 / 120, False)
        self.assertTrue(.03 < max(pg.mixer.Channel(i).get_volume() for i in (10,11)) < .06)

    def test_menu_animation_keeps_world_and_random_state_intact(self):
        a, g = self.app, self.game
        before = g.rng.getstate(), g.changed
        a.menu = "pause"
        a.draw_menu()
        first = pg.image.tobytes(a.screen, "RGB")
        a.elapsed += .6
        a.draw_menu()
        self.assertNotEqual(first, pg.image.tobytes(a.screen, "RGB"))
        self.assertEqual((g.rng.getstate(), g.changed), before)

    def test_chart_blocks_underlying_controls_and_does_not_discover_terrain(self):
        a, g = self.app, self.game
        g.bandages = 1
        a.draw_panel()
        a.toggle_map()
        a.draw_chart()
        before = sum(t.seen for col in g.tiles for t in col)
        a.shortcut(pg.K_j)
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(1170, 670)))
        self.assertIsNone(g.job)
        self.assertTrue(a.map_open)
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=chart.coordinate(31, 32, True)))
        self.assertFalse(a.map_open)
        self.assertEqual(a.camera, list(g.world_position(31, 32)))
        self.assertEqual(sum(t.seen for col in g.tiles for t in col), before)
        self.assertFalse(g.route)
        a.recenter()
        self.assertEqual(a.camera, list(g.world_position()))

    def test_board_land_reboard_uses_one_canoe_at_same_berth(self):
        a, g = self.app, self.game
        g.tile(30, 30).obj = 40
        for x in range(31, 34):
            g.tiles[x][30] = Tile(art=1, obj=0, seen=True)
        self.assertTrue(g.request("board"))
        settle(g)
        self.assertEqual(g.position, (31, 30))
        for _ in range(3):
            a.selected = (30, 30)
            a.interact()
            settle(g)
            self.assertFalse(g.boating)
            self.assertEqual(g.tile(31, 30).obj, 40)
            a.selected = (31, 30)
            a.interact()
            settle(g)
            self.assertTrue(g.boating)
            self.assertEqual(g.position, (31, 30))
            self.assertEqual(g.tile(31, 30).obj, 0)

    def test_wreck_and_supply_cache_cannot_be_erased_or_landed_on(self):
        g = self.game
        g.tiles[31][30] = Tile(art=1, obj=36, seen=True)
        self.assertFalse(g.request("destroy", (31, 30)))
        g.inventory[C["ROHAXT"]] = 1
        self.assertFalse(g.request("build", (30, 30), 40))
        g.boating = True
        g.tiles[30][30] = Tile(art=1, obj=0, seen=True)
        g.tile(30, 31).cache = 0
        self.assertFalse(g.request("land", (30, 31)))

    def test_incomplete_shelter_and_fire_do_not_grant_finished_benefits(self):
        g = self.game
        t = g.tile(*g.position)
        t.obj, t.work = 46, 4
        g.inventory[C["ROHSTREICHHOLZ"]] = 1
        self.assertFalse(g.request("light"))
        self.assertFalse(g.request("build", product=39))
        t.obj = 45
        g.health = 60
        g._nightfall()
        self.assertEqual(g.state, "night")
        g.morning()
        g.morning()
        self.assertEqual((g.health, g.day), (40, 2))

    def test_fire_dying_en_route_does_not_consume_wood(self):
        g = self.game
        fire = g.tile(33, 30)
        fire.obj, fire.fuel = 35, .3
        g.inventory[144] = 1
        self.assertTrue(g.request("feed", (33, 30)))
        settle(g)
        self.assertEqual(g.inventory[144], 1)
        self.assertEqual((fire.obj, fire.fuel), (46, 0))
        self.assertNotIn("feed", g.journal.events)

    def test_diagonal_keyboard_can_pass_between_two_trunks_but_not_crates(self):
        g = self.game
        g.tile(31, 30).obj = g.tile(30, 31).obj = 25
        for _ in range(15):
            g.keyboard(0, 1, .05)
        self.assertEqual(g.position, (31, 31))
        g.x = g.y = 30
        for p in ((31, 30), (30, 31)):
            g.tile(*p).obj = -1
            g.tile(*p).cache = 0
        for _ in range(55):
            g.keyboard(0, 1, .05)
        self.assertEqual(g.position, (30, 30))

    def test_alert_restores_text_and_only_pauses_once(self):
        g = self.game
        g.health, g.water = 21, 0
        g.update(.1)
        self.assertEqual(g.state, "critical")
        g.save(self.app.save_path)
        resumed = Game.load(self.app.save_path)
        self.assertTrue(resumed.notice)
        resumed.state = "play"
        resumed.update(.1)
        self.assertEqual(resumed.state, "play")

    def test_zoom_anchors_cursor_and_clamps_short_lists(self):
        a = self.app
        point = (287, 319)
        with patch.object(a, "pointer", return_value=point):
            before = a.world_pointer(point)
            a.event(pg.event.Event(pg.MOUSEWHEEL, y=3))
            self.assertLess(math.dist(before, a.world_pointer(point)), 1)
        with patch.object(a, "pointer", return_value=(1050, 460)):
            a.set_tab("行动")
            a.event(pg.event.Event(pg.MOUSEWHEEL, y=-50))
            self.assertEqual(a.scroll, 0)

    def test_unripe_click_does_not_redirect_to_different_bush(self):
        a, g = self.app, self.game
        g.tile(30, 30).obj, g.tile(30, 30).crop = 29, 8
        g.tile(30, 31).obj = 29
        a.hitboxes = [(pg.Rect(470, 344, 20, 20), (30, 30), None)]
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(480, 350)))
        self.assertIsNone(g.job)
        self.assertFalse(g.route)
        self.assertIn("还没长熟", g.notice)
