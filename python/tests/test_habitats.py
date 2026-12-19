"""New scenery must preserve exploration, hit tests and shore travel."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import pygame as pg

from stillshore import flora, habitats, scenery
from stillshore.app import App
from stillshore.model import Game, C, LAKE
from stillshore.terrain import CHANNELS


def island():
    g = Game(42)
    g.finish_intro()
    for col in g.tiles:
        for t in col:
            t.seen = True
    return g


def pool(g):
    return {(x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col) if t.art == LAKE}


def centre(g):
    cells = pool(g)
    return next(p for p in sorted(cells) if all(q in cells for q in g.neighbors(*p)))


def finish(g):
    for _ in range(1500):
        if not (g.route or g.queued or g.job):
            return
        g.update(.05)
    raise AssertionError('did not reach the bank')


def click_app():
    app = App.__new__(App)
    app.game = island()
    app.camera = list(app.game.world_position(*centre(app.game)))
    app.zoom = 1.7
    app.menu,app.map_open,app.buttons,app.hitboxes = None,False,[],[]
    app.selected = app.game.position
    app.pointer = lambda: (480,360)
    return app


class HabitatTests(unittest.TestCase):
    def test_water_is_level_inland_and_connected_to_river(self):
        for seed in (0,1,4,42):
            g = Game(seed)
            lake = pool(g)
            self.assertGreaterEqual(len(lake),6)
            self.assertEqual(len({g.tile(*p).height for p in lake}),1)
            self.assertTrue(all(not g.tile(*p).kind and not g.walkable(*p,explored=False) for p in lake))
            self.assertTrue(any(q in lake for p in g.river for q in g.neighbors(*p)))
            self.assertFalse(any(g.tile(*q).art in (1,2) for p in lake for q in g.neighbors(*p)))
        self.assertFalse(pool(Game(3)))

    def test_same_seed_same_pool_and_tree_distribution(self):
        a,b = Game(42),Game(42)
        self.assertEqual(pool(a),pool(b))
        self.assertEqual([(t.art,t.obj) for col in a.tiles for t in col],
                         [(t.art,t.obj) for col in b.tiles for t in col])
        zones = {habitats.zone(a.seed,x,y,t) for x,col in enumerate(a.tiles)
                 for y,t in enumerate(col) if t.art != 1}
        self.assertGreaterEqual(len(zones),6)

    def test_click_middle_walks_to_dry_bank_and_drinks(self):
        app = click_app()
        g = app.game
        g.water = 50
        app.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
        self.assertEqual(app.selected,centre(g))
        self.assertEqual(g.queued.name,'drink')
        self.assertTrue(all(g.tile(*p).art != LAKE for p in g.route))
        self.assertEqual(g.water,50)
        finish(g)
        self.assertIn(g.position,g.lake_shore(centre(g)))
        self.assertGreater(g.water,65)

    def test_walk_only_stops_on_shore_and_save_restores_route(self):
        app = click_app()
        app.walk_only = lambda: True
        app.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
        g = app.game
        self.assertIsNone(g.queued)
        self.assertTrue(g.route)
        with TemporaryDirectory() as d:
            path = Path(d)/'lake.json'
            g.save(path)
            copy = Game.load(path)
        self.assertEqual(pool(g),pool(copy))
        finish(copy)
        self.assertIn(copy.position,copy.lake_shore(centre(g)))

    def test_fill_fish_irrigate_and_reject_construction(self):
        g = island()
        p = centre(g)
        g.waterskin = True
        g.inventory[C['ROHANGEL']] = 1
        self.assertTrue(g.request('fill',p))
        finish(g)
        self.assertEqual(g.stored_water,3)
        self.assertTrue(g.request('fish',p))
        finish(g)
        self.assertIn(g.position,g.lake_shore(p))
        self.assertFalse(g.request('search',p))
        self.assertTrue(g.prepare_build(p,39))
        self.assertTrue(all(g.tile(*q).art == 4 for q in g.lake_shore(p)))
        g.boating = True
        self.assertFalse(g.walkable(*p))

    def test_unknown_banks_do_not_reveal_or_attract_routes(self):
        g = island()
        p = centre(g)
        for q in pool(g)-{p}:
            g.tile(*q).seen = False
        self.assertEqual(g.lake_shore(p),set())
        self.assertIsNone(g.path(p,adjacent=True))
        self.assertEqual(scenery.shore_mask(g,*p),0)

    def test_tree_roots_stay_pickable_in_every_frame(self):
        for name in {s for group in habitats.SPECIES for s in group}:
            for v in range(6):
                for f in range(4):
                    s = flora.tree(name,v,f)
                    self.assertNotEqual(s.get_at((20,35)),s.get_colorkey())
                    self.assertNotEqual(s.get_at((20,43)),s.get_colorkey())
                    self.assertEqual(s.get_at((0,44)),s.get_colorkey())

    def test_pipes_cannot_turn_a_tree_into_another_species(self):
        g = island()
        p = next((x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                 if t.art == 0 and t.obj in (25,26,27,28))
        name = habitats.tree_name(g,*p)
        g.tile(*p).art = 4
        self.assertEqual(habitats.tree_name(g,*p),name)

    def test_lake_and_sea_animation_changes_without_rescanning_terrain(self):
        frames = []
        for sec in (0,.4):
            s = pg.Surface((90,90))
            scenery.surf(s,[(45,45,1)],1.5,(0,0),sec)
            scenery.glints(s,[(30,30,3,True)],1.5,(0,0),sec)
            frames.append(pg.image.tobytes(s,'RGB'))
        self.assertNotEqual(*frames)
        self.assertIs(scenery.water(True,1,0),scenery.water(True,1,0))

    def test_water_moves_and_source_banks_do_not_pick_as_water(self):
        for obj in CHANNELS:
            a = scenery.stream(obj,False,0)
            b = scenery.stream(obj,False,3)
            self.assertNotEqual(pg.image.tobytes(a,'RGB'),pg.image.tobytes(b,'RGB'))
            for p in scenery.channel(obj,False):
                self.assertNotEqual(a.get_at(p),a.get_colorkey())
        self.assertEqual(scenery.stream(18,False,0).get_at((24,21))[:3],scenery.ALPHA)
        self.assertNotEqual(scenery.riverbed(18,False).get_at((24,21))[:3],scenery.ALPHA)
