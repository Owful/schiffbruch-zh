"""Shore salvage from the first click through departure, including old journeys."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import pygame as pg
from stillshore import beacon, chart, foley, forage, timing
from stillshore.app import App
from stillshore.model import C, Game, Tile


def until(g, done=lambda g:not (g.route or g.queued or g.job)):
    for _ in range(900):
        if done(g):
            return
        g.update(.05)
    raise AssertionError((g.state,g.position,g.job,g.route))


def save_load(g):
    with TemporaryDirectory() as folder:
        path = Path(folder)/"trip.json"
        g.save(path)
        return Game.load(path)


def coast():
    g = Game(42)
    g.finish_intro()
    g.x,g.y = 30,30
    g.animals.clear()
    g.finds.clear()
    for x in range(27,34):
        for y in range(27,34):
            g.tiles[x][y] = Tile(art=2,obj=-1,seen=True) if y<=30 else Tile(seen=True)
    g.lamp_parts = [3,1,0,2]
    g.inventory = {144:1,149:1}
    return g


class Keeper(unittest.TestCase):
    def test_four_real_boxes_search_cancel_and_rewards(self):
        g = Game(42)
        g.finish_intro()
        for i,(p,part) in enumerate(list(beacon.boxes(g))):
            g.x,g.y = next(q for q in g.neighbors(*p) if g.walkable(*q,explored=False))
            g.reveal()
            if i==0:
                self.assertFalse(g.request("open",p))
                self.assertTrue(g.request("search",p))
                until(g)
                self.assertEqual(g.lamp_parts,[])
                g.inventory[C["ROHHAMMER"]] = 1
                self.assertTrue(g.request("open",p))
                until(g,lambda a:a.job and a.job.elapsed>2.5)
                g.cancel()
                self.assertEqual(g.lamp_parts,[])
                self.assertEqual(g.tile(*p).cache,part)
            before = sum(g.inventory.values())
            self.assertTrue(g.request("open",p))
            g.update(.1)
            self.assertTrue(g.request("open",p))
            self.assertEqual(g.job.elapsed,.1)
            self.assertEqual([t for t,name,*_ in foley.cues(g,g.job,0) if name=="hammer.wav"],
                             [t*g.job.duration for t in timing.BOX_HITS])
            g = save_load(g)
            until(g)
            self.assertEqual(len(g.lamp_parts),i+1)
            self.assertEqual(g.lamp_parts[-1],part)
            self.assertEqual(sum(g.inventory.values())-before,6)
            self.assertFalse(g.request("open",p))
            self.assertIn(beacon.PARTS[part][3],g.journal.summary(g))
        self.assertEqual(set(g.lamp_parts),set(range(4)))
        self.assertTrue(g.request("beacon",p))
        until(g)
        self.assertEqual(g.lamp_site,p)

    def test_old_save_no_duplicate_loot(self):
        g = Game(88)
        g.finish_intro()
        for p,i in list(beacon.boxes(g)):
            if i in (0,2):
                g.tile(*p).cache = -1
        with TemporaryDirectory() as folder:
            path = Path(folder)/"old.json"
            g.save(path)
            data = json.loads(path.read_text("utf-8"))
            del data["lamp_parts"],data["lamp_site"]
            restored = Game._decode(data)
            self.assertEqual(restored.lamp_parts,[0,2])
            self.assertEqual(restored.inventory,g.inventory)
            self.assertEqual(list(beacon.boxes(restored)),list(beacon.boxes(g)))
            self.assertEqual(save_load(restored).lamp_parts,[0,2])
            self.assertEqual(beacon.salvage(restored,4),"")

    def test_unfinished_lamp_walk_interrupt_reload_and_collision(self):
        g = coast()
        p = 33,30
        self.assertTrue(g.request("beacon",p))
        g = save_load(g)
        self.assertEqual(g.queued.target,p)
        until(g,lambda a:a.job and a.job.elapsed>2)
        self.assertEqual((g.x,g.y),g.job.aim)
        self.assertTrue(g.request("beacon",p))
        self.assertGreater(g.job.elapsed,2)
        g.cancel()
        self.assertEqual(g.inventory,beacon.COST)
        self.assertIsNone(g.lamp_site)
        g.x,g.y = p
        self.assertTrue(g.request("beacon",p))
        g.update(.05)
        self.assertEqual(g.job.elapsed,0)
        until(g,lambda a:a.job.elapsed>1)
        g = save_load(g)
        until(g)
        g = save_load(g)
        self.assertEqual(g.lamp_site,p)
        self.assertEqual(chart.pin(g,*p),"岸灯")
        self.assertIn("岸灯",g.prepare_build(p,42))
        self.assertTrue(g.walkable(*p))
        self.assertTrue(g.trunk_in_way(*g.find_root(p,-1)))
        self.assertFalse(g.request("beacon",p))
        self.assertEqual(g.inventory,{144:0,149:0})
        g.inventory[forage.MARK]=1
        self.assertFalse(g.request("use",p,forage.MARK))
        self.assertIn("那盏灯",g.journal.summary(g)[0])

    def test_not_inland_or_on_regrowing_shell(self):
        g = coast()
        p = g.position
        g.lamp_parts.pop()
        self.assertFalse(g.request("beacon",p))
        g.lamp_parts.append(2)
        self.assertFalse(g.request("beacon",(29,29)))
        g.finds[p] = forage.SHELL
        g.regrow[p] = g.day+3
        self.assertFalse(g.request("beacon",p))
        g.finds.clear()
        del g.inventory[149]
        self.assertFalse(g.request("beacon",p))
        self.assertIn("藤蔓缺1",g.notice)
        self.assertEqual(g.inventory[144],1)

    def test_only_boost_valid_sos_and_both_memories_ring_once(self):
        g = coast()
        g.lamp_site = g.position
        g.inventory[C["ROHFERNROHR"]] = 1
        g.tile(31,30).obj = 42
        g.update(.1)
        self.assertEqual(g.signal,0)
        t = g.tile(28,30)
        t.obj,t.fuel = 35,20
        g.update(.1)
        self.assertAlmostEqual(g.signal,312.5)
        g.inventory[forage.CHIME] = 1
        g.update(.1)
        self.assertAlmostEqual(g.signal,312.5+390.625)
        g.state = "rescue_depart"
        g.rescue = {"ship":[800,400],"outer":[801,400]}
        g.update(.1)
        g.update(.1)
        self.assertEqual(g.state,"credits")
        self.assertEqual(g.audio_events,["归岸风铃"])

    def test_invalid_saved_pages_site_and_aim(self):
        g = coast()
        for pages,site in [([1,1],None),([0,1,2,3],[30,28]),([True],None),([0],[30,30])]:
            with self.assertRaises(ValueError):
                beacon.restore(coast(),dict(lamp_parts=pages,lamp_site=site))
        g.request("beacon",g.position)
        g.job.aim = (40,32)
        with self.assertRaises(ValueError):
            save_load(g)

    def test_book_focus_real_click_and_install(self):
        with TemporaryDirectory() as folder:
            a = App(folder,42)
            g = a.game
            g.finish_intro()
            a.enter_journey(g)
            g.inventory = {144:1,149:1,C["ROHHAMMER"]:1}
            p,i = next(beacon.boxes(g))
            a.frame_dt = .1
            def click(x,y):
                a.buttons.clear()
                a.pointer = lambda:(x,y)
                a.draw_world()
                a.draw_panel()
                a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
            click(1236,170)
            click(1190,218)
            self.assertTrue(a.lamp_page)
            before = sum(t.seen for col in g.tiles for t in col)
            click(1100,540)
            self.assertEqual(sum(t.seen for col in g.tiles for t in col),before)
            self.assertNotEqual(a.selected,p)
            g.x,g.y = next(q for q in g.neighbors(*p) if g.walkable(*q,explored=False))
            g.reveal()
            g.lamp_parts = [n for n in range(4) if n!=i]
            click(1100,540)
            self.assertEqual(a.selected,p)
            self.assertFalse(g.route)
            x,y = a.to_screen(*g.world_position(*p))
            click(x,y-8)
            self.assertEqual(g.job.name,"open")
            until(g)
            click(990,270)
            self.assertEqual(a.scrap,0)
            click(1100,540)
            self.assertEqual((g.queued or g.job).name,"beacon")
            until(g)
            self.assertEqual(g.lamp_site,p)
            a.draw_world()
            a.draw_panel()
            a.draw_chart()
            a.draw_night()
