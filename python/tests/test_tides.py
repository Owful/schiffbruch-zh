"""Playable fishing, rescue gates and the two-channel score."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import pygame as pg
from test_shore_update import clearing
from test_island_life import copy_game, finish, reel, at_water
from test_seasons import advance
from stillshore import rescue, fishing, soundtrack, voyage, forage
from stillshore.model import C, Tile, LAKE


class Fishing(TestCase):
    def cast(self):
        g = clearing()
        g.inventory[C["ROHANGEL"]] = 1
        g.tile(31,30).art = LAKE
        g.search_count = 26
        self.assertTrue(g.request("fish"))
        return g

    def test_saved_cast_and_next_seed(self):
        g = self.cast()
        g.pulling = True
        advance(g,lambda:fishing.state(g.job)=='follow')
        other = copy_game(g)
        self.assertEqual(other.job.duel,g.job.duel)
        self.assertEqual(other.search_count,g.search_count)
        self.assertFalse(other.pulling)
        for game in (g,other):
            reel(game)
            finish(game)
            self.assertTrue(game.own(forage.FISH))

    def test_constant_hold_or_idle_fails(self):
        for hand in (False,True):
            for hold in (False,True):
                g = at_water(LAKE) if hand else self.cast()
                if hand:
                    self.assertTrue(g.request("scoop"))
                    advance(g,lambda:bool(g.job))
                j = g.job
                g.pulling = hold
                finish(g)
                self.assertTrue(j.duel['resolved'])
                self.assertEqual(j.grade,0)
                self.assertFalse(g.own(forage.FISH))


class Lights(TestCase):
    def camp(self):
        g = clearing()
        g.inventory[C["ROHFERNROHR"]] = 1
        g.tiles[30][31] = Tile(art=1,obj=0,seen=True)
        g.tiles[31][30] = Tile(art=0,obj=35,fuel=800,seen=True,fire_id=1)
        g.tiles[29][29] = Tile(art=0,obj=42,seen=True)
        return g

    def test_log_and_lights(self):
        g = self.camp()
        g.signal = rescue.CHART-1
        g.update(.1)
        self.assertEqual(g.signal,rescue.CHART)
        g.inventory[C["ROHKARTE"]] = 1
        g.signal = rescue.RIDGE-1
        g.update(.1)
        self.assertEqual(g.signal,rescue.RIDGE)
        self.assertFalse(g.request("watch"))
        origin = g.position
        area,_ = rescue.ridges(g)[0]
        g.x,g.y = max(area,key=lambda p:rescue.metres(g,p))
        g.reveal()
        self.assertTrue(g.request("watch"))
        finish(g)
        g = copy_game(g)
        self.assertEqual(g.sighting,g.position)
        self.assertFalse(g.surveyed)
        self.assertFalse(g.request("watch"))
        g.x,g.y = origin
        # Existing saves that already completed the survey retain the old coastline.
        rescue.restore(g,{"surveyed":True})
        self.assertTrue(g.surveyed)
        g.signal = rescue.FIRES-1
        self.assertIn("需要相隔",rescue.spacing(g,(26,30)))
        self.assertIn("点燃后",rescue.spacing(g,(25,30)))
        g.tiles[26][30] = Tile(art=0,obj=35,fuel=800,seen=True,fire_id=2)
        g.update(.1)
        self.assertEqual(g.signal,rescue.FIRES)
        g.tiles[25][30],g.tiles[26][30] = g.tiles[26][30],Tile(art=0,obj=-1,seen=True)
        g.update(.1)
        self.assertGreater(g.signal,rescue.FIRES)
        g.signal = rescue.HAIL-1
        g.update(.1)
        self.assertEqual(g.signal,rescue.HAIL)
        g.tile(25,30).fuel = 0
        self.assertFalse(rescue.reply(g,rescue.code(g)))
        self.assertEqual(g.signal,rescue.HAIL)
        g.tile(25,30).fuel = 100
        self.assertFalse(rescue.missing(g))
        a = SimpleNamespace(game=g,elapsed=0,buttons=[],back=lambda:setattr(a,"menu",None))
        voyage.open_log(a)
        voyage.replay(a)
        voyage.send(a,1)
        self.assertFalse(a.answer)
        for i,long in enumerate(rescue.code(g)):
            self.assertEqual(voyage.flash(g,.75+1.15*i),(i,bool(long)))
        a.elapsed += 5
        for bit in rescue.code(g):
            voyage.send(a,1-bit)
        self.assertTrue(a.reply_error)
        self.assertEqual(g.signal,rescue.HAIL)
        voyage.key(a,pg.K_SPACE)
        a.elapsed += 5
        for bit in rescue.code(g):
            voyage.key(a,pg.K_2 if bit else pg.K_1)
        self.assertEqual(g.signal,rescue.RESCUED)
        self.assertIsNone(a.menu)

    def test_legacy_and_alternative_beacon(self):
        g = self.camp()
        g.signal = rescue.RIDGE+1
        rescue.restore(g,{})
        self.assertTrue(g.surveyed)
        g.lamp_site = (37,30)
        self.assertTrue(rescue.relay(g,rescue.lights(g)[1]))
        g.lamp_site = (36,30)
        self.assertFalse(rescue.relay(g,rescue.lights(g)[1]))


class Music(TestCase):
    def test_overlapping_loops_without_runtime_decode(self):
        pg.mixer.init()
        pg.mixer.set_num_channels(max(17,pg.mixer.get_num_channels()))
        g = clearing()
        s = soundtrack.Score()
        self.assertEqual(len(s.tracks),13)
        with patch.object(pg.mixer,'Sound',side_effect=AssertionError):
            for _ in range(50):
                s.update(g,.1,False,1)
            old = s.current
            s.length = 0
            for _ in range(19):
                s.update(g,.1,False,1)
            self.assertNotEqual(old,s.current)
            for i in (10,11):
                self.assertTrue(pg.mixer.Channel(i).get_busy())
                self.assertGreater(pg.mixer.Channel(i).get_volume(),.65)
                pg.mixer.Channel(i).stop()
