"""Field actions through actual game updates, including the .11 pickup crash."""
import hashlib
import json
import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

import pygame as pg

from stillshore import critters as c, forage as f, foley, habitats, wildlife
from stillshore.app import App, ASSETS
from stillshore.model import Game, Job, NAMES, RECIPES, Tile


def finish(g, dt=.05):
    for _ in range(900):
        if not (g.route or g.queued or g.job):
            return
        g.update(dt)
    raise AssertionError("行动没有结束")


def clearing(name="沙蟹",offset=1):
    g = Game(42)
    g.finish_intro()
    g.x = g.y = 30
    for x in range(23,38):
        for y in range(23,38):
            g.tiles[x][y] = Tile(art=2, obj=-1, seen=True)
            g.finds.pop((x,y),None)
    home = 30+offset,30
    g.animals = {home:c.Animal(name,*home,home)}
    return g,home


class FieldTests(unittest.TestCase):
    def test_all_base_finds_and_basket_notifications(self):
        g,p = clearing()
        g.inventory[f.BASKET] = 1
        for i in (143,145,147,149):
            with self.subTest(i=i):
                g.finds[p] = i
                g.regrow.pop(p,None)
                self.assertTrue(g.request("gather",p))
                finish(g)
                n = 2 if i in f.PLANTS else 1
                self.assertEqual(g.notice,f"拾取 {NAMES[i]} ×{n}。")
                self.assertEqual(g.inventory[i],n)
                self.assertEqual(g.journal.loot[i],n)
                self.assertFalse(g.request("gather",p))
        self.assertEqual(g.journal.gathered,6)

    def test_sparse_and_migrate_once(self):
        g = Game(3)
        self.assertEqual(len(g.finds),43)
        g,p = clearing(offset=2)
        for x in range(24,36):
            g.finds[x,30] = 149
        g.finds[30,31] = f.MARK
        g.regrow[24,30] = 4
        self.assertTrue(g.request("gather",p))
        with TemporaryDirectory() as d:
            path = Path(d)/"save.json"
            g.save(path)
            raw = json.loads(path.read_text("utf-8"))
            for key in ("animals","catches","sparse_finds"):
                raw.pop(key)
            old = Game._decode(raw)
            self.assertEqual(old.finds[p],149)
            self.assertEqual(old.finds[30,31],f.MARK)
            self.assertEqual(old.regrow[24,30],4)
            self.assertLess(len(old.finds),len(g.finds))
            self.assertEqual(old.memories,g.memories)
            self.assertTrue(old.animals)
            old.save(path)
            new = Game.load(path)
            self.assertEqual(new.finds,old.finds)
            finish(new)
            self.assertEqual(new.inventory[149],1)

    def test_flee_boundaries_and_return(self):
        for name in c.NET:
            g,p = clearing(name)
            a = g.animals[p]
            g.update(.1)
            self.assertGreater(a.x,p[0]+.4)
            for _ in range(80):
                g.update(.05)
                self.assertLessEqual(math.dist(p,(a.x,a.y)),a.radius)
            self.assertGreater(a.x,p[0])
            g.x = 24
            for _ in range(160):
                g.update(.05)
            self.assertEqual((a.x,a.y),p)

    def test_beach_corner_and_flight_over_stream(self):
        g,p = clearing()
        a = g.animals[p]
        g.tiles[32][30] = Tile(art=1,seen=True)
        g.tiles[31][29] = Tile(art=0,obj=25,seen=True)
        g.tiles[31][31] = Tile(art=0,obj=-1,kind=1,seen=True)
        for _ in range(32):
            g.update(.01)
            self.assertNotIn(a.point, ((32,30),(31,29)))
        self.assertEqual(a.point,(32,31))
        g,p = clearing("蜻蜓")
        g.tiles[32][30] = Tile(art=4,obj=5,seen=True)
        g.update(.1)
        self.assertEqual(g.animals[p].point,(32,30))
        self.assertGreater(g.animals[p].lift,.5)

    def test_return_around_water(self):
        g,p = clearing()
        a = g.animals[p]
        g.x = 24
        a.x,a.y = a.goal = (33,30)
        g.tiles[32][30] = Tile(art=1, seen=True)
        for _ in range(90):
            g.update(.05)
            self.assertNotEqual(a.point,(32,30))
            self.assertLessEqual(math.dist(p,(a.x,a.y)),a.radius)
        self.assertEqual(a.point,p)

    def test_wait_for_rest_or_use_correct_net(self):
        for name,net in c.NET.items():
            for dt in (.1,1/60):
                g,p = clearing(name)
                self.assertTrue(g.request("catch",p))
                finish(g,dt)
                self.assertFalse(g.catches)
                g,p = clearing(name)
                g.animals[p].rest = 1.35
                self.assertTrue(g.request("catch",p))
                finish(g,dt)
                self.assertEqual(g.catches,{name:1})
                g,p = clearing(name)
                g.inventory[net] = 1
                self.assertTrue(g.request("catch",p))
                self.assertEqual(g.job.product,net)
                finish(g,dt)
                self.assertFalse(g.catches, "挥网期间动物应能跑出网圈")
                g,p = clearing(name)
                # Use the outer edge of the net. A quiet step all the way
                # into the animal's personal space can still scare it off.
                g.x = p[0]-1.60
                g.inventory[net] = 1
                g.sneaking = True
                self.assertTrue(g.request("catch",p))
                finish(g,dt)
                self.assertEqual(g.catches,{name:1})
                self.assertEqual(g.own(f.CRAB),name=="沙蟹")
                self.assertIn(c.NOTES[name],g.journal.summary(g))
                self.assertFalse(g.request("catch",p))
                self.assertFalse(g.animals[p].visible(g))
                g.day = 4
                self.assertTrue(g.animals[p].visible(g))

    def test_catch_save_restore_and_cancel(self):
        g,p = clearing("蜻蜓",4)
        g.inventory[f.BUG_NET] = 1
        self.assertTrue(g.request("catch",p))
        self.assertIsNotNone(g.queued)
        with TemporaryDirectory() as d:
            path = Path(d)/"journey.json"
            g.save(path)
            g = Game.load(path)
            g.sneaking = True
            finish(g)
            self.assertEqual(g.catches,{"蜻蜓":1})
            g.save(path)
            g = Game.load(path)
            self.assertFalse(g.request("catch",p))
            self.assertEqual(g.catches,{"蜻蜓":1})
            g,p = clearing()
            g.inventory[f.CRAB_NET] = 1
            g.animals[p].rest = .8
            g.request("catch",p)
            g.update(.08)
            g.save(path)
            self.assertEqual(Game.load(path).animals,g.animals)
            g.cancel()
            finish(g)
            self.assertFalse(g.catches)
            g = Game.load(path)
            finish(g)
            self.assertEqual(g.inventory[f.CRAB],1)
            self.assertEqual(g.journal.loot[f.CRAB],1)

    def test_fog_and_weather(self):
        g,p = clearing("粉蝶")
        g.tile(*p).seen = False
        self.assertIsNone(c.closest(g))
        self.assertFalse(g.request("catch",p))
        g.tile(*p).seen = True
        g.day = 3
        self.assertIsNone(c.closest(g))
        self.assertFalse(g.request("catch",p))
        g.day = 4
        self.assertEqual(c.closest(g),p)
        g.boating = True
        self.assertIsNone(c.closest(g))
        self.assertFalse(g.request("catch",p))

    def test_craft_scoop_roast_eat(self):
        g,p = clearing(offset=5)
        g.inventory = dict(f.RECIPES[f.CRAB_NET])
        self.assertTrue(g.request("craft",product=f.CRAB_NET))
        finish(g)
        g.sneaking = True
        self.assertTrue(g.request("catch",p))
        finish(g)
        g.food = 60
        self.assertFalse(g.request("craft",product=f.ROAST))
        self.assertTrue(g.own(f.CRAB))
        t = g.tile(*g.position)
        t.obj,t.fuel = 35,100
        self.assertTrue(g.request("craft",product=f.ROAST))
        finish(g)
        self.assertFalse(g.own(f.CRAB))
        self.assertTrue(g.own(f.ROAST))
        self.assertLess(g.food,60)
        self.assertTrue(g.request("use",product=f.ROAST))
        finish(g)
        self.assertGreater(g.food,81)
        self.assertFalse(g.own(f.ROAST))

    def test_animal_pixel_picking_shift_and_key(self):
        with TemporaryDirectory() as d:
            a = App(d,42)
            try:
                for zoom in (1,1.5,2):
                    g,p = clearing()
                    g.inventory[f.CRAB_NET] = 1
                    g.animals[p].rest = .75
                    a.enter_journey(g)
                    a.zoom = zoom
                    a.walk_only = lambda:False
                    a.pointer = lambda:(0,0)
                    a.draw_world()
                    box,home,_,_ = a.animal_hits[0]
                    self.assertEqual(a.animal_at(box.center),home)
                    self.assertIsNone(a.animal_at(box.topleft))
                    a.pointer = lambda:box.center
                    a.draw_panel()
                    click = pg.event.Event(pg.MOUSEBUTTONDOWN,button=1)
                    a.walk_only = lambda:True
                    a.event(click)
                    self.assertIsNone(g.queued)
                    self.assertIsNone(g.job)
                    a.walk_only = lambda:False
                    a.event(click)
                    self.assertEqual(g.job.name,"catch")
                    g.update(.1)
                    a.draw_world()
                    pic,_ = wildlife.swing(g,g.job,pg.Rect(460,320,22,32),a.to_screen,zoom)
                    self.assertEqual(pic.get_at((0,0)).a,0)
                    finish(g)
                    self.assertTrue(g.own(f.CRAB))
                g,p = clearing()
                a.enter_journey(g)
                a.shortcut(pg.K_f)
                self.assertEqual(g.queued.name,"catch")
            finally:
                pg.quit()

    def test_recipe_and_surface_sounds(self):
        g,p = clearing()
        choices = set()
        samples = set()
        for name in ("sand","water","forest","rock","grass"):
            for take in (0,1):
                for action in ("search","gather"):
                    choices.add("field_"+action+"_"+name+"_"+str(take)+".wav")
        for item in RECIPES:
            choices.add(foley.sound(g,Job("craft",p,4,item),0))
        self.assertEqual(len(choices),20+len(RECIPES))
        for name in choices:
            with wave.open(str(ASSETS/"sounds"/name),"rb") as w:
                self.assertEqual((w.getframerate(),w.getnchannels()),(44100,2))
                samples.add(hashlib.sha256(w.readframes(w.getnframes())).digest())
        self.assertEqual(len(samples),len(choices))
        t = g.tile(*p)
        self.assertEqual(foley.surface(g,p),"sand")
        t.art = 4
        self.assertEqual(foley.surface(g,p),"water")
        t.art,t.obj = 0,25
        self.assertEqual(foley.surface(g,p),"forest")
        t.height,t.obj = 3,-1
        self.assertEqual(foley.surface(g,p),"rock")
        t.height = 1
        g.seed = next(i for i in range(500) if habitats.zone(i,*p,t)==habitats.MEADOW)
        self.assertEqual(foley.surface(g,p),"grass")

    def test_audio_alternation_pickup_and_cancel(self):
        with TemporaryDirectory() as d:
            a = App(d,42)
            try:
                g,p = clearing()
                for index in range(2):
                    g.request("search")
                    a.audio.update(g,.01,False)
                    self.assertFalse(pg.mixer.Channel(6).get_busy())
                    g.job.elapsed = .20*g.job.duration
                    a.audio.update(g,.01,False)
                    expected = a.audio.sounds[f"field_search_sand_{index}.wav"]
                    self.assertIs(pg.mixer.Channel(6).get_sound(),expected)
                    g.cancel()
                    a.audio.update(g,.01,False)
                    self.assertFalse(pg.mixer.Channel(6).get_busy())
                g.finds[g.position] = f.SHELL
                g.request("gather")
                g.job.elapsed = .44*g.job.duration
                a.audio.update(g,.01,False)
                self.assertIs(pg.mixer.Channel(7).get_sound(),a.audio.sounds["field_pebble.wav"])
                a.audio.update(g,.01,True)
                self.assertFalse(pg.mixer.Channel(7).get_busy())
                g.cancel()
                for i in RECIPES:
                    g.job = Job("craft",p,4,i)
                    g.job.elapsed = .4
                    a.audio.update(g,.01,False)
                    self.assertIs(pg.mixer.Channel(6).get_sound(),a.audio.sounds[f"field_craft_{i}.wav"])
            finally:
                pg.quit()
