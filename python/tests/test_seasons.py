"""Daylight, the transition to sleep, seasonal resources and the calendar UI."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import pygame as pg
from stillshore import critters, dusk, forage as f, seasons as s
from stillshore.app import App
from stillshore.model import Game, Tile


def island():
    game = Game(42)
    game.finish_intro()
    game.finds.clear()
    game.animals.clear()
    game.x,game.y = 30,30
    for x in range(27,34):
        for y in range(27,34):
            game.tiles[x][y] = Tile(art=4,obj=-1,height=1,seen=True)
    return game


def advance(g,done):
    for _ in range(400):
        g.update(.05)
        if done():
            return
    raise AssertionError((g.state,g.notice,g.job,g.route))


class CalendarTest(unittest.TestCase):
    def test_clock_and_last_job(self):
        g = island()
        self.assertEqual(s.clock(0),"06:00")
        self.assertEqual(s.clock(s.BEDTIME),"21:00")
        g.minute = 719.9
        g.update(.1)
        self.assertGreater(g.minute,720)
        self.assertTrue(g.request("search"))
        advance(g,lambda:g.job is None)
        self.assertEqual(g.state,"play")
        g.tile(31,30).obj = 39
        g.inventory.update(f.RECIPES[f.LANTERN])
        g.minute = 899.9
        self.assertTrue(g.request("craft",product=f.LANTERN))
        g.update(.1)
        self.assertEqual(g.minute,900)
        self.assertIsNotNone(g.job)
        self.assertFalse(g.request("search"))
        advance(g,lambda:g.state=="night")
        self.assertEqual(g.position,(31,30))
        self.assertTrue(g.own(f.LANTERN))
        g.morning()
        self.assertEqual((g.day,g.minute),(2,0))
        self.assertFalse(g.dusk_notice)

    def test_year_turns_and_old_saves(self):
        g = island()
        g.start_season = s.AUTUMN
        for day in range(1,14):
            self.assertEqual(g.season,((day-1)//3+2)%4)
            self.assertEqual(g.weather_name,s.forecast(day,s.AUTUMN))
            if day==3:
                g.minute = 874.2
                with TemporaryDirectory() as d:
                    file = Path(d)/"save.json"
                    g.save(file)
                    g = Game.load(file)
                    self.assertEqual((g.season,g.minute),(s.AUTUMN,874.2))
                    saved = json.loads(file.read_text(encoding="utf-8"))
                    saved.pop("start_season")
                    saved.update(minute=720,dusk_notice=True,dusk_spoken=True)
                    old = Game._decode(saved)
                    self.assertEqual(old.season,s.SPRING)
                    self.assertFalse(old.dusk_notice or old.dusk_spoken)
                    old.update(.1)
                    self.assertGreater(old.minute,720)
                    with self.assertRaises(ValueError):
                        Game._decode(dict(saved,start_season=-1))
            g.health = 100
            g.state = "night"
            g.morning()

    def test_bloom_and_lantern(self):
        g = island()
        for p in ((30,30),(31,30)):
            g.finds[p] = f.HERB
        self.assertTrue(g.request("gather",(30,30)))
        advance(g,lambda:not (g.job or g.queued))
        self.assertFalse(g.own(f.MOON))
        g.minute = 780
        self.assertTrue(g.request("gather",(31,30)))
        advance(g,lambda:not (g.job or g.queued))
        self.assertEqual((g.inventory[f.HERB],g.inventory[f.MOON]),(2,1))
        self.assertIsNone(g.find_at((31,30)))
        self.assertFalse(g.request("craft",product=f.LANTERN))
        g.inventory.update({f.SHELL:1,149:1})
        self.assertTrue(g.request("craft",product=f.LANTERN))
        g.update(.1)
        g.cancel()
        self.assertTrue(g.own(f.MOON))
        self.assertTrue(g.request("craft",product=f.LANTERN))
        advance(g,lambda:not g.job)
        self.assertTrue(g.own(f.LANTERN))
        self.assertFalse(any(g.own(i) for i in f.RECIPES[f.LANTERN]))
        with TemporaryDirectory() as d:
            file = Path(d)/"lamp.json"
            g.save(file)
            saved = Game.load(file)
            self.assertTrue(saved.own(f.LANTERN))
            self.assertEqual(saved.journal.loot[f.MOON],1)
            saved.day += 3
            self.assertEqual(saved.find_at((31,30)),f.HERB)

    def test_harvest(self):
        g = island()
        crop,berry = g.tile(29,30),g.tile(29,31)
        crop.obj,berry.obj = 38,29
        for season,rates in enumerate(((1.2,1),(1,1.25),(1,.86),(.85,.48))):
            g.day = 2 if season in (s.WINTER,s.AUTUMN) else 1
            g.start_season = season
            crop.crop = berry.crop = 10
            g.update(.1)
            self.assertAlmostEqual(crop.crop,10-.1*rates[0])
            self.assertAlmostEqual(berry.crop,10-.1*rates[1])
        g.start_season = s.AUTUMN
        g.finds[(30,30)] = f.CAP
        self.assertTrue(g.request("gather",(30,30)))
        advance(g,lambda:not g.job)
        self.assertEqual(g.inventory[f.CAP],2)

    def test_activity_follows_daylight(self):
        g = island()
        fly = critters.Animal("蜻蜓",30,30,(30,30))
        for season,when in enumerate((720,765,675,630)):
            g.start_season = season
            g.day = 2 if season>=2 else 1
            g.minute = when-40
            self.assertEqual(fly.visible(g),season!=s.WINTER)
            self.assertEqual(s.light(season,g.minute)[1],0)
            self.assertFalse(s.bloom(g))
            g.minute = when+60
            self.assertTrue(s.bloom(g))
            self.assertFalse(fly.visible(g))
            self.assertEqual(s.light(season,g.minute)[1],1)
            self.assertEqual(s.insects(g)>0,season!=s.WINTER)
        g.day,g.start_season = 3,s.SPRING
        self.assertFalse(s.insects(g))
        self.assertEqual(s.forecast(10,0),"小雪")
        self.assertEqual(s.forecast(12,0),"风雪")

    def test_winter_arrival(self):
        with TemporaryDirectory() as d:
            a = App(d,42)
            a.ask_new_game()
            a.pointer = lambda:(399,378)
            a.draw_menu()
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
            self.assertEqual(a.first_season,s.WINTER)
            a.pointer = lambda:(200,525)
            a.draw_menu()
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
            self.assertEqual(a.game.state,"intro")
            self.assertEqual(Game.load(a.save_path).season,s.WINTER)
            a.game.finish_intro()
            self.assertEqual(a.game.weather_name,"小雪")

    def test_lights_and_menu(self):
        with TemporaryDirectory() as d:
            a = App(d,42)
            g = island()
            a.enter_journey(g)
            a.camera = list(g.world_position())
            a.pointer = lambda:(0,0)
            a.frame_dt = .04
            g.finds[29,31] = f.HERB
            g.finds[31,31] = f.HERB
            g.tile(31,31).seen = False
            g.tile(29,30).obj = 39
            g.tile(30,31).obj = 46
            lit = g.tile(31,30)
            lit.obj,lit.fuel = 35,400
            seen = sum(t.seen for c in g.tiles for t in c)
            views = set()
            for season in range(4):
                g.start_season = season
                a.draw_world()
                self.assertFalse(a.light.centres)
                views.add(pg.image.tobytes(a.screen.subsurface(dusk.VIEW),"RGB"))
            self.assertEqual(len(views),4)
            g.start_season = s.SUMMER
            g.inventory[f.LANTERN] = 1
            g.minute = 861
            for a.zoom in (1.,1.6,2.):
                a.draw_world()
                kinds = [k for k,x,y in a.light.centres]
                self.assertCountEqual(kinds,["door","fire","bloom","carried"])
                self.assertIsNotNone(a.light.lantern)
            self.assertEqual(seen,sum(t.seen for c in g.tiles for t in c))
            def click(x,y):
                a.pointer = lambda:(x,y)
                a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
            a.draw_panel()
            click(740,25)
            self.assertEqual(a.menu,"calendar")
            a.draw_menu()
            click(886,230)
            self.assertEqual(a.calendar_index,s.WINTER)
            self.assertEqual(g.season,s.SUMMER)
            a.draw_menu()
            click(855,552)
            self.assertIsNone(a.menu)
            self.assertEqual(g.minute,861)
            if a.audio.enabled:
                a.audio.update(g,.1,False)
                before = a.audio.cricket_level
                self.assertGreater(before,0)
                g.start_season = s.WINTER
                a.audio.update(g,.1,False)
                self.assertLess(a.audio.cricket_level,before)
