"""Play through environmental gestures including retarget and save boundaries."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")

import pygame as pg
from stillshore import actor, activities, foley, forage, hearth, timing, woodland
from stillshore.model import C, Game, Tile


def clearing():
    g = Game(42)
    g.finish_intro()
    g.x,g.y = 30,30
    g.animals.clear()
    for x in range(27,34):
        for y in range(27,34):
            g.tiles[x][y] = Tile(art=0,obj=-1,height=1,seen=True)
            g.finds.pop((x,y),None)
    g.inventory = {C["ROHAXT"]:1,C["ROHSTREICHHOLZ"]:1}
    return g


def finish(g):
    for _ in range(240):
        if not (g.job or g.route or g.queued):
            return
        g.update(.05)
    raise AssertionError("job never settled")


def until(g,t):
    while g.queued:
        g.update(.02)
    while g.job and g.job.elapsed<t:
        g.update(.02)


def restore(g):
    with TemporaryDirectory() as folder:
        save = Path(folder)/"journey.json"
        g.save(save)
        return Game.load(save)


class WoodlandTests(unittest.TestCase):
    def test_interrupt_before_and_after_cut(self):
        g = clearing()
        p = (31,30)
        g.tile(*p).obj = 27
        self.assertTrue(g.request("chop",p))
        until(g,timing.BREAK-.1)
        g.cancel()
        self.assertEqual(g.tile(*p).obj,27)
        self.assertNotIn(p,g.finds)
        self.assertTrue(g.request("chop",p))
        until(g,timing.LAND+.2)
        self.assertFalse(g.own(144))
        g.move_to((29,30))
        finish(g)
        g = restore(g)
        self.assertEqual(g.find_at(p),forage.WOODPILE)
        self.assertIsNone(g.trunk_bounds(*p))
        self.assertFalse(g.request("build",p,39))
        self.assertTrue(g.request("gather",p))
        finish(g)
        self.assertEqual(g.journal.loot,{143:1,144:2})
        self.assertFalse(g.request("gather",p))
        self.assertEqual(g.inventory[144],2)

    def test_fall_pose_pivot_and_single_award_after_restore(self):
        for p in ((31,30),(30,31)):
            g = clearing()
            g.tile(*p).obj = 26
            g.request("chop",p)
            cues = foley.cues(g,g.job or g.queued,0)
            self.assertEqual(sum(name.startswith("tree_axe") for _,name,_,_ in cues),5)
            self.assertEqual(sum(name=="tree_fall.wav" for _,name,_,_ in cues),1)
            until(g,timing.BREAK+.15)
            g = restore(g)
            art,pivot = woodland.performance(g,g.job,0,None)
            upright = art.get_bounding_rect()
            until(g,timing.LAND+.03)
            fallen,pivot2 = woodland.performance(g,g.job,0,None)
            self.assertEqual(pivot,pivot2)
            self.assertGreater(fallen.get_bounding_rect().w,upright.w)
            self.assertFalse(g.own(144))
            until(g,timing.LIFT+.03)
            self.assertTrue(g.own(144))
            self.assertIsNone(g.find_at(p))
            g = restore(g)
            finish(g)
            self.assertEqual(g.journal.loot,{144:2,143:1})
            self.assertIn("原木 ×2",g.notice)

    def test_tree_gesture_uses_trunk_side_and_stable_roots(self):
        g = clearing()
        for p in ((30,30),(31,30)):
            g.x,g.y = p
            g.tile(*p).obj = 25
            self.assertTrue(g.request("search",p))
            self.assertEqual(activities.facing_left(g,g.job), g.tree_root(*p)[0]<p[0])
            for variant in range(4):
                g.job.variant = variant
                shots = []
                for step in (.1,.27,.34,.47):
                    g.job.elapsed = g.job.duration*step
                    pic,r = woodland.performance(g,g.job,.5,None)
                    self.assertGreater(pic.get_at((int(r.x),int(r.y))).a,0)
                    shots.append(pg.image.tobytes(pic,"RGBA"))
                self.assertGreaterEqual(len(set(shots)),3)
            finish(g)
            self.assertTrue(g.own(143))
            self.assertEqual(g.tile(*p).obj,25)

    def test_berry_reach_then_eat(self):
        g = clearing()
        p = g.position
        t = g.tile(*p)
        t.obj,g.food = 29,40
        self.assertTrue(g.request("eat",p))
        self.assertGreater(g.job.duration,2)
        until(g,1.)
        kneel = activities.frame(g,g.job).get_bounding_rect()
        self.assertLess(kneel.height,actor.travel(57,0).get_bounding_rect().height)
        self.assertLess(g.food,40)
        self.assertEqual(t.crop,0)
        finish(g)
        self.assertGreater(t.crop,0)
        self.assertGreater(g.food,59)


class HearthTests(unittest.TestCase):
    def test_restore_queued_fire_preserves_the_approach(self):
        g = clearing()
        p = (33,30)
        g.inventory.update({143:5,144:4})
        self.assertTrue(g.request("build",p,46))
        route = g.route.copy()
        self.assertNotIn(p,route)
        g = restore(g)
        self.assertEqual(g.route,route)
        finish(g)
        self.assertIn(g.position,g.neighbors(*p))
        self.assertEqual(g.tile(*p).obj,46)

    def test_build_from_here_then_light_feed_remove(self):
        g = clearing()
        p = g.position
        g.inventory.update({143:5,144:5})
        self.assertTrue(g.request("build",p,46))
        self.assertTrue(g.route)
        finish(g)
        self.assertIn(g.position,g.neighbors(*p))
        self.assertFalse(g.walkable(*p))
        self.assertEqual(g.tile(*p).obj,46)
        for action in ("light","feed","destroy"):
            self.assertTrue(g.request(action,p))
            self.assertNotIn(p,g.route)
            finish(g)
            self.assertNotEqual(g.position,p)
        self.assertTrue(g.walkable(*p))
        self.assertFalse(g.own(144))

    def test_keyboard_path_and_old_save(self):
        for obj in (35,46):
            g = clearing()
            p = (31,30)
            t = g.tile(*p)
            t.obj,t.fuel = obj,400
            self.assertFalse(g.walkable(*p))
            self.assertNotIn(p,g.path((32,30)))
            g.move_to(p)
            self.assertFalse(g.route)
            for _ in range(16):
                g.keyboard(2,1,.05)
                self.assertNotEqual(g.position,p)
            g.x,g.y = p
            g = restore(g)
            self.assertIn(g.position,g.neighbors(*p))
            self.assertEqual(g.tile(*p).obj,obj)

    def test_ring_does_not_shrink_with_fuel(self):
        t = Tile(obj=35)
        frames = []
        for stage in range(1,6):
            t.fuel = stage*160
            a,_ = hearth.fire(t,.2,0)
            b,_ = hearth.fire(t,.47,1)
            self.assertNotEqual(pg.image.tobytes(a,"RGB"),pg.image.tobytes(b,"RGB"))
            frames.append(a)
        self.assertEqual(len({pg.image.tobytes(s,"RGB") for s in frames}),5)
        self.assertEqual(len({pg.image.tobytes(s.subsurface((0,39,45,6)),"RGB") for s in frames}),1)
