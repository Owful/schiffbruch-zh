"""Regression checks for travelling through old and newly generated woods."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pygame as pg

from stillshore.app import App
from stillshore.model import C, Game, Tile, TREES


def grove():
    game = Game(42)
    game.finish_intro()
    game.x, game.y = 21, 42
    for x in range(18, 25):
        for y in range(39, 46):
            game.tiles[x][y] = Tile(art=0, obj=-1, seen=True)
    return game


def finish(game):
    for _ in range(300):
        if not (game.route or game.queued or game.job):
            return
        game.update(.05)
    raise AssertionError("Did not finish travelling or working")


class ForestTests(unittest.TestCase):
    def test_old_dense_wood_can_be_crossed_and_revealed_without_felling(self):
        game = grove()
        for x in range(18, 25):
            for y in range(39, 46):
                if (x, y) not in ((21, 42), (22, 43)):
                    game.tile(x, y).obj = 25
        game.tile(23, 44).seen = False
        game.move_to((22, 43))
        self.assertEqual(len(game.route), 2)
        through = game.route[0]
        self.assertFalse(game.tile(23, 44).seen)
        finish(game)
        self.assertEqual(game.position, (22, 43))
        self.assertEqual(game.tile(*through).obj, 25)
        self.assertTrue(game.tile(23, 44).seen)

    def test_retarget_cancels_search_and_resume_finishes_it_once(self):
        game = grove()
        tree = (24, 42)
        game.tile(*tree).obj = 34
        self.assertTrue(game.request("search", tree))
        game.update(.1)
        game.move_to((21, 43))
        finish(game)
        self.assertEqual(game.position, (21, 43))
        self.assertFalse(game.journal.loot)
        game.request("search", tree)
        game.update(.2)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "journey.json"
            game.save(path)
            loaded = Game.load(path)
        self.assertEqual(loaded.route, game.route)
        self.assertEqual(loaded.tree_root(*tree), game.tree_root(*tree))
        for g in (loaded, game):
            finish(g)
            self.assertEqual(g.position, tree)
            self.assertIn("树下找到", g.notice)
            self.assertIn("×", g.notice)
            self.assertEqual(g.tile(*tree).obj, 34)
        self.assertEqual(loaded.inventory, game.inventory)
        self.assertEqual(loaded.journal.loot, game.journal.loot)

    def test_manual_slide_and_off_centre_path_avoid_the_trunk(self):
        game = grove()
        for obj in TREES:
            game.x, game.y = x, y = 21, 42
            game.tile(x, y).obj = obj
            u, v = game.tree_root(x, y)
            sign = 1 if u > x else -1
            self.assertTrue(game.trunk_in_way(u, v))
            self.assertTrue(game.keyboard(sign, 0, .16))
            self.assertNotEqual(game.x-x, -(game.y-y))
            # Start beyond the trunk, with the direct line to the next
            # cell crossing its footprint. Never jump or tunnel through it.
            game.x, game.y = x + .45*sign, y - .45*sign
            target = (x-sign, y)
            self.assertTrue(game.trunk_in_way(*target))
            game.move_to(target)
            for _ in range(80):
                if not game.route:
                    break
                self.assertFalse(game.trunk_in_way(*game.route_aim()))
                game.update(.05)
                l, r, top, bottom = game.trunk_bounds(x, y)
                self.assertFalse(l < game.x < r and top < game.y < bottom)
            self.assertEqual((game.x, game.y), target)

    def test_new_woods_leave_gaps_and_keep_buildable_trees(self):
        for seed in range(10):
            game = Game(seed)
            trees = {(x, y) for x, col in enumerate(game.tiles)
                     for y, t in enumerate(col) if t.obj in TREES}
            self.assertTrue(any(game.tile(*p).obj == 34 and not game.tile(*p).kind for p in trees))
            self.assertTrue(any(t.obj == 29 for col in game.tiles for t in col))
            roots = {p: game.world_position(*game.tree_root(*p)) for p in trees}
            for x, y in trees:
                self.assertFalse({(x+1, y), (x, y+1), (x+1, y+1)} <= trees)
                for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                    self.assertFalse(all((x+i*dx, y+i*dy) in trees for i in range(1, 4)))
                    if (x+dx, y+dy) in roots:
                        self.assertGreaterEqual(math.dist(roots[x, y], roots[x+dx, y+dy]), 21)
            for x in range(58):
                for y in range(58):
                    count = sum((x+i, y+j) in trees for i in range(3) for j in range(3))
                    self.assertLessEqual(count, 4)


class ForestInputTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(folder.name, 42)
        self.game = grove()
        self.app.enter_journey(self.game)
        self.app.frame_dt = .1
        self.app.zoom = 2
        self.app.pointer = lambda: (0, 0)

    def click(self):
        self.app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))

    def panel(self):
        for _ in range(5):
            self.app.buttons.clear()
            self.app.draw_panel()
        return {e.key: e.x for e in self.app.actionbar.entries if e.enabled}

    def test_real_tree_click_then_search_and_separate_chop(self):
        a, g = self.app, self.game
        g.inventory[C["ROHAXT"]] = 1
        tree = (23, 42)
        g.tile(*tree).obj = 25
        x, y = a.to_screen(*g.world_position(*g.tree_root(*tree)))
        a.pointer = lambda: (round(x), round(y-8))
        a.draw_world()
        self.assertEqual(a.inspected_tile(), tree)
        self.assertEqual(len(a.preview_steps), 2)
        self.click()
        self.assertEqual(g.route[-1], tree)
        self.assertIsNone(g.queued)
        walking = self.panel()
        self.assertIn("stop", walking)
        a.shortcut(pg.K_e)
        self.assertEqual(g.queued.name, "search")
        finish(g)
        self.assertEqual(g.position, tree)
        self.assertEqual(g.tile(*tree).obj, 25)
        self.assertIn("树下找到", g.notice)
        arrived = self.panel()
        self.assertEqual(arrived["search"], walking["search"])
        self.assertEqual(arrived["chop"], walking["chop"])
        a.pointer = lambda: (arrived["chop"]+60, 684)
        self.click()
        self.assertEqual(g.job.name, "chop")
        finish(g)
        self.assertEqual(g.tile(*tree).obj, -1)
        self.assertIsNone(g.trunk_bounds(*tree))
        self.assertEqual(g.inventory[144], 2)

    def test_shift_uses_ground_and_does_not_eat(self):
        a, g = self.app, self.game
        dest = (23, 42)
        g.tile(*dest).obj = 29
        g.tile(23, 43).obj = 34
        a.pointer = lambda: a.to_screen(*g.world_position(*dest))
        pg.key.set_mods(pg.KMOD_LSHIFT)
        self.addCleanup(pg.key.set_mods, 0)
        a.draw_world()
        self.assertTrue(a.walk_only())
        self.assertEqual(a.inspected_tile(), dest)
        self.assertEqual(a.preview_steps[-1], dest)
        self.click()
        self.assertIsNone(g.queued)
        finish(g)
        self.assertEqual(g.position, dest)
        self.assertEqual(g.tile(*dest).crop, 0)

    def test_preview_does_not_reveal_fog_or_suggest_a_hidden_path(self):
        a, g = self.app, self.game
        dest = (23, 42)
        g.tile(*dest).obj = 34
        for p in g.neighbors(*dest):
            g.tile(*p).seen = False
        self.assertTrue(g.path(dest))
        a.preview_walk(dest)
        self.assertFalse(a.preview_steps)
        self.assertTrue(all(not g.tile(*p).seen for p in g.neighbors(*dest)))
        g.reveal(1)
        a.preview_walk(dest)
        self.assertEqual(len(a.preview_steps), 2)
        g.inventory[C["ROHAXT"]] = 1
        g.tile(21, 43).obj = 25
        a.selected = dest
        a.command("chop")
        self.assertFalse(g.job or g.queued)
        entries = self.panel()
        self.assertNotIn("chop", entries)
        a.pointer = lambda: (entries["treehouse"]+60, 684)
        self.click()
        self.assertEqual(a.tab, "建造")
        self.assertEqual(a.scroll, a.scroll_limit())
