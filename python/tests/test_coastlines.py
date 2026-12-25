"""Sea work, canoe projection and four independent coastal observations."""
import math
import unittest
import wave
from pathlib import Path
from test_island_life import copy_game, finish, at_water
from test_shore_update import clearing
from test_seasons import advance
from stillshore import canoe, foley, forage, rescue, timing, shake
from stillshore.model import C, Game, Job, Tile, RECIPES, craft_seconds, project


class Sea(unittest.TestCase):
    def boat(self):
        g = clearing()
        g.boating = True
        for x in range(28,33):
            for y in range(28,33):
                g.tiles[x][y] = Tile(art=1,obj=0,seen=True)
        return g

    def heading_matches(self,g,start):
        a,b = project(*start)
        c,d = project(g.x,g.y)
        u,v = canoe.unit(g.canoe_heading)
        angle = math.atan2(d-b,c-a)-math.atan2(v*.5,u)
        self.assertGreater(math.cos(angle),.9998)

    def test_keyboard_path_and_stop(self):
        g = self.boat()
        for dx,dy in ((1,0),(0,1),(0,-1),(-1,0),(1,-1),(-1,1),(-1,-1),(1,1)):
            start = (g.x,g.y)
            self.assertTrue(g.keyboard(dx,dy,.05))
            self.heading_matches(g,start)
        g.x,g.y = 30,30
        for dest in ((30,31),(31,31),(31,30),(30,30)):
            g.move_to(dest)
            self.assertEqual(g.route,[dest])
            start = g.position
            finish(g)
            self.heading_matches(g,start)
        self.assertEqual(copy_game(g).canoe_heading,g.canoe_heading)

    def test_land_and_board_again(self):
        g = self.boat()
        g.canoe_heading = 135
        g.tiles[30][31] = Tile(art=2,obj=-1,seen=True)
        self.assertTrue(g.request('land',(30,31)))
        advance(g,lambda:not g.boating)
        g = copy_game(g)
        self.assertEqual(g.tile(30,30).phase,135)
        self.assertTrue(g.request('board',(30,30)))
        advance(g,lambda:g.boating)
        self.assertEqual(g.canoe_heading,135)

    def test_three_pulls_and_no_early_award(self):
        g = self.boat()
        self.assertTrue(g.request("search"))
        self.assertAlmostEqual(g.job.duration,5.4)
        g.cancel()
        g.tile(31,30).obj = 36
        self.assertTrue(g.request('inspect',(31,30)))
        self.assertAlmostEqual(g.job.duration,5.4)
        g.cancel()
        self.assertTrue(g.request('salvage',(31,30)))
        for i in range(56):
            g.update(.1)
        self.assertTrue(g.request('salvage',(31,30)))
        g = copy_game(g)
        self.assertAlmostEqual(g.job.duration,8.1)
        self.assertEqual(timing.sweep(g.job,timing.sea_steps(g,g.job))[0],2)
        self.assertFalse(g.own(C["ROHFERNROHR"]))
        g.cancel()
        self.assertFalse(g.own(C["ROHFERNROHR"]))
        self.assertTrue(g.request('salvage',(31,30)))
        finish(g)
        self.assertTrue(g.own(C["ROHFERNROHR"]))

    def test_swimmer_must_be_able_to_return(self):
        g = at_water(1)
        g.tile(31,30).obj = 36
        g.stamina = 30
        self.assertFalse(g.request("salvage",(31,30)))
        self.assertIsNone(g.job)
        self.assertIn("体力",g.notice)


class Coastlines(unittest.TestCase):
    def start(self,seed):
        g = Game(seed)
        g.finish_intro()
        g.inventory.update({C["ROHKARTE"]:1,C["ROHFERNROHR"]:1})
        return g

    def test_ridges_are_reachable_and_do_not_reveal_island(self):
        for seed in (0,1,28,42,59,111):
            g = self.start(seed)
            before = sum(t.seen for col in g.tiles for t in col)
            land = rescue.ground(g)
            for side,(cells,h) in enumerate(rescue.ridges(g)):
                sites = {p for p in cells if rescue.metres(g,p)>=h}
                self.assertGreaterEqual(len(sites),4)
                self.assertTrue(sites<=land)
                self.assertEqual({rescue.bearing(g,p)[0] for p in sites},{side})
            self.assertEqual(before,sum(t.seen for col in g.tiles for t in col))
            self.assertEqual(rescue.course(g),"")

    def test_old_first_sighting_and_rechart(self):
        g = self.start(42)
        p = max(rescue.ridges(g)[0][0],key=lambda q:rescue.metres(g,q))
        rescue.restore(g,dict(surveyed=False,sighting=list(p)))
        self.assertEqual(copy_game(g).observations,[p])
        bay = rescue.bay_site(g)
        rescue.restore(g,dict(surveyed=True,sighting=list(p),bay=list(bay)))
        self.assertTrue(rescue.can_revisit(g))
        self.assertEqual(rescue.destination(g),bay)
        g.signal = 72*3600
        g.rechart = True
        g = copy_game(g)
        self.assertIsNone(rescue.destination(g))
        for k in (3,0,2,1):
            cells,h = rescue.ridges(g)[k]
            points = [p for p in cells if rescue.metres(g,p)>=h]
            g.x,g.y = points[0]
            g.reveal()
            self.assertTrue(g.request('watch'))
            finish(g)
            g = copy_game(g)
            g.x,g.y = points[-1]
            g.reveal()
            self.assertFalse(g.request('watch'))
        self.assertFalse(g.rechart)
        self.assertEqual(g.signal,72*3600)
        self.assertEqual(g.bay,bay)
        self.assertFalse(rescue.can_revisit(g))

    def test_signal_caps_follow_the_coastlines(self):
        g = self.start(42)
        for i,(outer,h) in enumerate(rescue.ridges(g)):
            rescue.advance(g,500,True,[g.position])
            self.assertEqual(g.signal,rescue.CAPS[i])
            g.x,g.y = max(outer,key=lambda p:rescue.metres(g,p))
            g.reveal()
            self.assertTrue(g.request("watch"))
            finish(g)
        rescue.advance(g,500,True,[g.position])
        self.assertEqual(g.signal,rescue.FIRES)


class Handwork(unittest.TestCase):
    def test_implement_durations(self):
        for item in RECIPES:
            if item not in forage.RECIPES and item!=181:
                self.assertGreaterEqual(craft_seconds(item),5)
            elif item in forage.RECIPES and item not in forage.STACK:
                self.assertGreater(craft_seconds(item),3.8)
        self.assertEqual(craft_seconds(forage.GRILLED),2.25)
        self.assertEqual(craft_seconds(181),3.5)

    def test_trees_sync_and_sample_tails(self):
        g = clearing()
        g.tile(30,30).obj = 26
        j = Job('search',g.position,5.,level=2,beats=[0,0,0],variant=1)
        j.duration = shake.release(j)+2.03
        chop = Job('chop',g.position,timing.CHOP_SECONDS)
        for job in (j,chop):
            ends = {}
            cues = foley.cues(g,job,0)
            for start,name,volume,channel in cues:
                self.assertGreaterEqual(start,ends.get(channel,0))
                with wave.open(str(Path(__file__).resolve().parents[2]/'bin'/'sounds'/name),'rb') as wav:
                    ends[channel] = start+wav.getnframes()/wav.getframerate()
            self.assertLessEqual(max(ends.values()),timing.LOGS_READY if job is chop else j.duration)
            if job is chop:
                self.assertEqual(len({name for _,name,_,_ in cues[:-1]}),3)
                for cue,hit in zip(cues,timing.STROKES):
                    self.assertAlmostEqual(cue[0]+.12,hit)
            else:
                for i in range(3):
                    self.assertAlmostEqual(cues[i][0]+.35,shake.peak(j,i))
