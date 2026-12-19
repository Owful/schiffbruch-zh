"""Animation continuity, landing the net, and the shape of watered ground."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pygame as pg

from stillshore import activities, critters, foley
from stillshore.model import Game, Job, Tile, LAKE, SIZE


def sample(g, job):
    frame = activities.frame(g, job)
    if frame is not None:
        return hashlib.sha256(pg.image.tobytes(frame, "RGBA")).digest()


class ActionTests(unittest.TestCase):
    def test_search_alternates_without_consuming_loot_rng(self):
        g = Game(42)
        g.finish_intro()
        state = g.rng.getstate()
        sequences = set()
        for _ in range(4):
            self.assertTrue(g.request("search"))
            self.assertIsNone(sample(g, g.job))
            frames = []
            for i in range(1, 41):
                g.job.elapsed = i*g.job.duration/40
                frames.append(sample(g, g.job))
            self.assertIsNone(frames[-1])
            self.assertGreater(len(set(frames)), 21)
            sequences.add(tuple(frames))
            g.cancel()
        self.assertEqual(len(sequences), 4)
        self.assertEqual(g.rng.getstate(), state)

    def test_search_gestures_vary_with_surface(self):
        g = Game(42)
        sites = {}
        for x, col in enumerate(g.tiles):
            for y, t in enumerate(col):
                if t.obj == -1 and t.art in (0, 2) or 1 <= t.obj <= 18:
                    kind = foley.surface(g, (x,y))
                    if kind != "water" or 1 <= t.obj <= 18:
                        sites[kind] = (x, y)
        self.assertEqual(set(sites), {"sand","forest","grass","water","rock"})
        takes = {tuple(sample(g, Job("search",p,1.8,elapsed=u))
                       for u in (.34,.51,1.04,1.17)) for p in sites.values()}
        self.assertEqual(len(takes), 5)

    def test_fishing_resumes_and_stows(self):
        g = Game(42)
        g.finish_intro()
        p = next((x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                 if t.art == LAKE and any(g.tile(*q).obj == -1 and g.tile(*q).art == 4
                                          for q in g.neighbors(x,y)))
        g.x, g.y = next(q for q in g.neighbors(*p) if g.tile(*q).obj == -1 and g.tile(*q).art == 4)
        g.reveal(1)
        g.job = Job("fish",p,4.,elapsed=2.67)
        with TemporaryDirectory() as d:
            path = Path(d)/"test.json"
            g.save(path)
            b = Game.load(path)
        frames = set()
        for _ in range(27):
            self.assertEqual(sample(g,g.job), sample(b,b.job))
            frames.add(sample(g,g.job))
            g.update(.05)
            b.update(.05)
        self.assertGreater(len(frames), 16)
        self.assertIsNone(g.job)
        self.assertIsNone(b.job)
        self.assertEqual(b.food, g.food)

    def test_save_after_contact_does_not_repeat_capture(self):
        g = Game(42)
        g.finish_intro()
        home, a = next(iter(g.animals.items()))
        g.x, g.y = home
        g.reveal(1)
        a.rest = .7
        g.inventory[critters.NET[a.name]] = 1
        self.assertTrue(g.request("catch",home))
        for _ in range(5):
            g.update(.05)
        self.assertTrue(g.job.hit)
        self.assertFalse(g.catches)
        with TemporaryDirectory() as d:
            path = Path(d)/"test.json"
            g.save(path)
            b = Game.load(path)
        self.assertEqual(g.job,b.job)
        for _ in range(15):
            b.update(.05)
        self.assertEqual(b.catches, {a.name:1})


class BankTests(unittest.TestCase):
    def test_no_salt_diagonal_or_uphill_seepage(self):
        g = Game(7,generate=False)
        g.tiles = [[Tile() for _ in range(SIZE)] for _ in range(SIZE)]
        g.tiles[30][30] = Tile(art=0,obj=5,height=1)
        for p in ((31,30),(31,31),(29,29),(30,29),(29,30),(28,30),(10,10)):
            g.tiles[p[0]][p[1]] = Tile(art=0,obj=-1,height=1)
        g.tile(30,29).height = 2
        g.tile(29,30).kind = 1
        g.tiles[32][30] = Tile(art=0,obj=-1,height=1)
        g.irrigate()
        self.assertEqual(g.tile(31,30).art,4)
        for p in ((29,29),(30,29),(28,30),(10,10)):
            self.assertEqual(g.tile(*p).art,0,p)

    def test_connected_banks_and_room_to_plant(self):
        for seed in (*range(12),52,58):
            g = Game(seed)
            wet = {(x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                   if t.art == 4 and not g.freshwater(t)}
            sources = {(x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                       if g.freshwater(t)}
            reached = set(sources)
            for _ in range(3):
                reached.update({q for p in reached if p in sources or not g.tile(*p).kind
                                for q in g.neighbors(*p) if q in wet
                                and g.tile(*q).height == g.tile(*p).height})
            self.assertFalse(wet-reached,seed)
            plots = {p for p in wet if not g.tile(*p).kind and g.tile(*p).obj == -1
                     and g.tile(*p).cache < 0 and p not in g.finds}
            largest = 0
            while plots:
                group = {plots.pop()}
                todo = list(group)
                while todo:
                    for q in g.neighbors(*todo.pop()):
                        if q in plots:
                            plots.remove(q)
                            group.add(q)
                            todo.append(q)
                largest = max(len(group),largest)
            self.assertGreaterEqual(largest,4,seed)

    def test_old_file_recalculates_water_without_removing_farm(self):
        g = Game(42)
        g.finish_intro()
        x,y = next((x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                   if t.art == 0 and not t.kind and t.obj == -1 and (x,y) not in g.finds)
        t = g.tile(x,y)
        t.obj,t.art,t.crop = 38,4,10.
        with TemporaryDirectory() as d:
            path = Path(d)/"test.json"
            g.save(path)
            old = json.loads(path.read_text("utf-8"))
            del old["bank_soil"]
            path.write_text(json.dumps(old),"utf-8")
            b = Game.load(path)
            farm = b.tile(x,y)
            self.assertEqual((farm.obj,farm.art,farm.crop),(38,0,10.))
            b.save(path)
            self.assertEqual(Game.load(path).tiles,b.tiles)
