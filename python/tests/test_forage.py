"""River joins, picking, inventory, exploration and old-journey migration."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

import pygame as pg

from stillshore import chart, forage as f, keepsakes, scenery, wildlife
from stillshore.app import App
from stillshore.model import Game, C, Tile, project


def settle(g):
    for _ in range(2000):
        if not (g.route or g.queued or g.job):
            return
        g.update(.1)
    raise AssertionError("行动没有结束")


def camp():
    g = Game(55)
    g.finish_intro()
    g.x = g.y = 30
    for x in range(26,35):
        for y in range(26,35):
            g.tiles[x][y] = Tile(art=0,height=1,obj=-1,seen=True)
            g.finds.pop((x,y),None)
    return g


class ForageTests(unittest.TestCase):
    def test_seeded_edges_meet_and_width_varies(self):
        for seed in (1,12,42,55):
            g = Game(seed)
            prev, widths = None, set()
            for x,y in g.river:
                t = g.tile(x,y)
                keys = scenery.river_keys(g,x,y)
                path = scenery.channel(t.obj,t.reverse,keys)
                w = scenery.section_widths(t.obj,keys)
                wx,wy = project(x,y,t.height)
                def end(i):
                    return (wx-28+path[i][0],wy-30+path[i][1],w[i])
                if prev:
                    self.assertEqual(prev,end(0))
                prev = end(-1)
                widths.update(w)
            self.assertGreater(len(widths),4)

    def test_spawns_and_landmark_fog(self):
        for seed in range(8):
            g = Game(seed)
            self.assertEqual(g.finds,Game(seed).finds)
            self.assertEqual(sum(i in f.STORY for i in g.finds.values()),3)
            self.assertTrue(set(f.SOURCES).issubset(g.finds.values()))
            for p,i in g.finds.items():
                self.assertTrue(g.walkable(*p,explored=False))
                if not g.tile(*p).seen:
                    self.assertIsNone(g.find_at(p))
                    self.assertIsNone(chart.pin(g,*p))
            g.finish_intro()
            self.assertTrue(any(g.find_at(p) for p in g.finds))

    def test_migration_save_mid_walk_restore_then_collect_once(self):
        g = camp()
        with TemporaryDirectory() as folder:
            path = Path(folder)/'g.json'
            g.save(path)
            data = json.loads(path.read_text(encoding='utf-8'))
            del data["finds"],data["memories"],data["journal"]["gathered"]
            path.write_text(json.dumps(data),encoding='utf-8')
            old = Game.load(path)
            self.assertTrue(old.finds)
            self.assertEqual(old.tiles,g.tiles)
            self.assertEqual(g.rng.getstate(),old.rng.getstate())
            p = (33,31)
            g.finds[p] = f.SHELL
            self.assertTrue(g.request("gather",p))
            g.update(.2)
            g.save(path)
            copy = Game.load(path)
            settle(copy)
            self.assertEqual(copy.position,p)
            self.assertEqual(copy.inventory[f.SHELL],1)
            self.assertFalse(copy.request("gather",p))
            copy.save(path)
            reloaded = Game.load(path)
            self.assertIsNone(reloaded.find_at(p))
            reloaded.day += 4
            self.assertEqual(reloaded.find_at(p),f.SHELL)

    def test_cancel_gather_craft_and_use(self):
        g = camp()
        g.finds[g.position] = f.HERB
        g.inventory = {f.HERB:2,f.SHELL:1,f.BALM:1}
        g.health = 65
        before = g.inventory.copy()
        for name,item in (("gather",-1),("craft",f.BALM),("use",f.BALM)):
            self.assertTrue(g.request(name,product=item))
            g.update(.15)
            g.cancel()
            self.assertEqual(g.inventory,before)
        self.assertEqual(g.find_at(g.position),f.HERB)
        self.assertTrue(g.request("craft",product=f.BALM))
        settle(g)
        self.assertEqual(g.inventory[f.BALM],2)
        self.assertTrue(g.request("use",product=f.BALM))
        settle(g)
        self.assertEqual(g.inventory[f.BALM],1)
        self.assertGreater(g.health,82)

    def test_equipment_and_regrowth(self):
        g = camp()
        g.inventory = {i:20 for i in f.SOURCES}
        for i in (f.MAT,f.BASKET,f.STRIKER):
            self.assertTrue(g.request("craft",product=i))
            settle(g)
            self.assertFalse(g.request("craft",product=i))
        g.finds[g.position] = f.REED
        self.assertTrue(g.request("gather"))
        settle(g)
        self.assertEqual(g.journal.loot[f.REED],2)
        self.assertFalse(g.find_at(g.position))
        for i in range(3):
            g.state="night"
            g.morning()
            self.assertEqual(g.health,100-8*(i+1))
            self.assertEqual(bool(g.find_at(g.position)),i==2)

    def test_rations_require_living_fire_and_do_not_auto_eat(self):
        g = camp()
        g.food = 40
        g.inventory = {f.CAP:2,147:1}
        self.assertFalse(g.request("craft",product=f.RATION))
        fire = g.tile(31,30)
        fire.obj,fire.fuel = 35,.1
        self.assertTrue(g.request("craft",product=f.RATION))
        settle(g)
        self.assertEqual(g.inventory[f.CAP],2)
        fire.obj,fire.fuel = 35,120
        self.assertTrue(g.request("craft",product=f.RATION))
        settle(g)
        self.assertLess(g.food,40)
        self.assertTrue(g.request("use",product=f.RATION))
        settle(g)
        self.assertGreater(g.food,65)
        self.assertFalse(g.own(f.RATION))

    def test_fire_tool_and_resin(self):
        g = camp()
        g.inventory = {f.STRIKER:1,f.RESIN:1,f.DRIFT:1}
        t = g.tile(*g.position)
        t.obj = 46
        self.assertTrue(g.request("light"))
        settle(g)
        self.assertEqual(t.obj,35)
        t.fuel = 100
        self.assertTrue(g.request("craft",product=f.KINDLING))
        settle(g)
        self.assertTrue(g.request("feed"))
        settle(g)
        self.assertGreater(t.fuel,300)
        self.assertFalse(g.own(f.KINDLING))

    def test_reusable_marker_and_build_protection(self):
        g = camp()
        g.inventory = {f.DRIFT:1,f.SHELL:1}
        self.assertTrue(g.request("craft",product=f.MARK))
        settle(g)
        self.assertTrue(g.request("use",product=f.MARK))
        settle(g)
        self.assertEqual(chart.pin(g,*g.position),"路标")
        self.assertTrue(g.prepare_build(g.position,39))
        self.assertTrue(g.request("gather"))
        settle(g)
        self.assertIsNone(chart.pin(g,*g.position))
        self.assertEqual(g.inventory[f.MARK],1)

    def test_story_any_order_and_chime(self):
        g = camp()
        g.inventory = {f.SHELL:2}
        for i,item in enumerate(reversed(f.STORY)):
            self.assertFalse(g.request("craft",product=f.CHIME))
            p = (31,30+i)
            g.finds[p] = item
            self.assertTrue(g.prepare_build(p,39))
            self.assertEqual(chart.pin(g,*p),"遗物")
            self.assertTrue(g.request("gather",p))
            settle(g)
            self.assertIsNone(chart.pin(g,*p))
        self.assertTrue(g.request("craft",product=f.CHIME))
        settle(g)
        self.assertIn("归岸风铃",g.audio_events)
        self.assertIn(f.NOTES[f.CHIME],g.journal.summary(g))
        self.assertEqual(len(g.memories),3)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"story.json"
            g.save(path)
            g = Game.load(path)
            self.assertEqual(set(g.memories),set(f.STORY))
        g.inventory[C["ROHFERNROHR"]] = 1
        g.tile(32,32).obj = 42
        g.tile(32,33).obj,g.tile(32,33).fuel = 35,120
        g.update(.1)
        self.assertAlmostEqual(g.signal,312.5)
        with wave.open(keepsakes.chime()) as chime:
            self.assertEqual(chime.getnframes(),44100)

    def test_validates_bad_pickup(self):
        g = camp()
        with TemporaryDirectory() as folder:
            path = Path(folder)/"story.json"
            g.save(path)
            data = json.loads(path.read_text(encoding='utf-8'))
            data["finds"].append([60,-1,100,0])
            with self.assertRaises(ValueError):
                Game._decode(data)

    def test_wildlife_reacts_and_renders(self):
        for name in ("蜻蜓","粉蝶","沙蟹"):
            far = wildlife.motion(name,30,10,5,1,(-100,-100))
            near = wildlife.motion(name,30,10,5,1,(20,10))
            if name == "沙蟹":
                self.assertGreater(near[0],far[0])
            else:
                self.assertLess(near[1],far[1])
            s = pg.Surface((80,80))
            s.blit(*wildlife.picture(name,30,30,5,1,(20,10),1,(0,0)))
            self.assertTrue(s.get_bounding_rect())

    def test_basket_and_marker_never_overwrite_regrowing_plant(self):
        g = camp()
        g.inventory[f.MARK] = 1
        g.finds[g.position] = f.CAP
        self.assertTrue(g.request("gather"))
        settle(g)
        self.assertFalse(g.request("use",product=f.MARK))
        self.assertTrue(g.own(f.MARK))
        self.assertEqual(g.finds[g.position],f.CAP)


class ClickTests(unittest.TestCase):
    def test_craft_then_apply_from_live_buttons(self):
        with TemporaryDirectory() as folder:
            a = App(folder,55)
            try:
                g = camp()
                a.enter_journey(g)
                g.health = 55
                g.inventory = {f.HERB:2,f.SHELL:1}
                def click(x,y):
                    a.buttons.clear()
                    a.pointer = lambda:(x,y)
                    a.draw_world()
                    a.draw_panel()
                    a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
                click(1172,173)
                click(1182,219)
                self.assertTrue(a.handwork)
                click(1075,260)
                self.assertEqual(g.job.product,f.BALM)
                settle(g)
                click(1116,174)
                self.assertEqual(a.tab,"背包")
                click(1210,218)
                self.assertEqual(g.job.name,"use")
                settle(g)
                self.assertFalse(g.own(f.BALM))
                self.assertGreater(g.health,72)
                click(1235,168)
                self.assertEqual(a.tab,"手记")
                a.draw_panel()
            finally:
                pg.quit()

    def test_click_shift_and_grass_at_three_scales(self):
        with TemporaryDirectory() as folder:
            a = App(folder,55)
            try:
                for zoom in (1.,1.5,2.):
                    g = camp()
                    p = (31,30)
                    g.finds[p] = f.SHELL
                    a.enter_journey(g)
                    a.zoom = zoom
                    a.pointer = lambda:(0,0)
                    a.draw_world()
                    center = a.to_screen(*g.world_position(*p))
                    self.assertIsNone(a.object_at(center))
                    rect,_,image = next(h for h in a.hitboxes if h[1]==p)
                    point = next((x,y) for x in range(rect.left,rect.right) for y in range(rect.top,rect.bottom)
                                 if a.object_at((x,y))==p)
                    a.pointer = lambda:point
                    click = pg.event.Event(pg.MOUSEBUTTONDOWN,button=1)
                    a.walk_only = lambda:True
                    a.event(click)
                    self.assertIsNone(g.queued)
                    g.cancel()
                    a.walk_only = lambda:False
                    a.event(click)
                    self.assertEqual(g.queued.name,"gather")
                    settle(g)
                    self.assertEqual(g.inventory[f.SHELL],1)
            finally:
                pg.quit()
