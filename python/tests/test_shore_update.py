"""Integration tests for targeting, persistent stock, fire mixtures and growth."""
from unittest import TestCase
from unittest.mock import patch
from test_seasons import island,advance
from test_island_life import copy_game, finish, hit, at_water
from stillshore import activities, botany, ecology, encounters, forage as f, fuel, quickbar, rhythm, seasons, soundtrack
from stillshore.app import App
from stillshore.model import Game,Tile,C,Job


def clearing():
    g = island()
    g.flowers.clear()
    g.plants.clear()
    return g


def frontend(g):
    a = App.__new__(App)
    a.game,a.selected = g,g.position
    return a


class Wreck(TestCase):
    def test_keyboard_from_adjacent_water_and_no_double_reward(self):
        for seed in (0,1,4,42,99):
            g = Game(seed)
            g.finish_intro()
            g.boating = True
            p = tuple(g.intro_wreck)
            g.x,g.y = next(q for q in g.neighbors(*p) if g.walkable(*q,explored=False))
            g.reveal()
            a = frontend(g)
            self.assertIn("望远镜",a.objective())
            self.assertTrue(a.interact())
            self.assertEqual(g.job.target,p)
            g.update(.1)
            g = copy_game(g)
            finish(g)
            self.assertTrue(g.own(C["ROHFERNROHR"]))
            self.assertEqual(g.rare,C["ROHFERNROHR"])
            self.assertIn("靠岸",frontend(g).objective())
            self.assertFalse(g.request("salvage",p))
            self.assertEqual(g.inventory[C["ROHFERNROHR"]],1)

    def test_holding_direction_at_wreck_does_not_cancel_e(self):
        import pygame as pg
        g = clearing()
        g.boating = True
        g.tiles[30][30] = Tile(art=1,obj=0,seen=True)
        g.tiles[31][30] = Tile(art=1,obj=36,seen=True)
        a = frontend(g)
        a.processed_keys = {pg.K_e}
        self.assertTrue(a.interact())
        for i in range(10):
            self.assertFalse(a.steer(1,0,.05))
            g.update(.05)
            a.processed_keys.clear()
        self.assertIsNotNone(g.job)
        finish(g)
        self.assertTrue(g.own(C["ROHFERNROHR"]))

    def test_diagonal_and_cabin_search_not_consuming_quest(self):
        g = clearing()
        g.boating = True
        for x in (30,31):
            for y in (30,31):
                g.tiles[x][y] = Tile(art=1,obj=0,seen=True)
        p = (31,31)
        g.tile(*p).obj = 36
        self.assertTrue(g.request("inspect",p))
        self.assertTrue(g.route)
        finish(g)
        self.assertFalse(g.own(C["ROHFERNROHR"]))
        self.assertTrue(g.request("inspect",p))
        finish(g)
        self.assertGreater(ecology.wait(g,p),0)
        self.assertTrue(g.request("salvage"))
        finish(g)
        self.assertTrue(g.own(C["ROHFERNROHR"]))

    def test_swimmer_can_salvage_map_and_return(self):
        g = at_water(1)
        g.tile(31,30).obj = 37
        self.assertTrue(frontend(g).interact())
        finish(g)
        self.assertTrue(g.own(C["ROHKARTE"]))
        self.assertFalse(g.own(C["ROHFERNROHR"]))
        self.assertTrue(frontend(g).interact())
        finish(g)
        self.assertFalse(g.swimming)


class Campsite(TestCase):
    def test_mix_does_not_spend_until_contact(self):
        g,p = clearing(),(33,30)
        t = g.tile(*p)
        t.obj,t.fuel = 35,118
        g.inventory = {f.DRY:3,f.RESIN:1}
        mix = {f.DRY:2,f.RESIN:1}
        self.assertFalse(g.request("feed",p,mix={145:1}))
        self.assertFalse(g.request("feed",p,mix={f.RESIN:-1}))
        self.assertTrue(g.request("feed",p,mix=mix))
        g.cancel()
        self.assertEqual(g.inventory[f.DRY],3)
        self.assertTrue(g.request("feed",p,mix=mix))
        g = copy_game(g)
        self.assertEqual(g.queued.mix,mix)
        finish(g)
        g = copy_game(g)
        t = g.tile(*p)
        self.assertEqual(g.inventory[f.DRY],1)
        self.assertEqual(set(t.blend),{144,f.DRY,f.RESIN})
        self.assertAlmostEqual(sum(t.blend.values()),t.fuel)
        self.assertGreater(g.fire_rate(t),g.fire_rate())
        before = t.fuel
        rate = g.fire_rate(t)
        g.update(.1)
        self.assertAlmostEqual(before-t.fuel,.1*rate)
        self.assertTrue(g.request("snuff",p))
        finish(g)
        self.assertEqual((t.obj,t.fuel,t.blend),(46,0,{}))

    def test_approach_cooking_turn_and_expiry(self):
        for x in (27,33):
            g = clearing()
            t = g.tile(x,30)
            t.obj,t.fuel = 35,70.
            g.inventory = {f.FISH:1}
            self.assertTrue(g.request("craft",product=f.GRILLED))
            self.assertEqual(g.queued.target,(x,30))
            advance(g,lambda:g.job is not None)
            self.assertEqual(activities.facing_left(g,g.job),x==27)
            self.assertIn(g.position,g.neighbors(x,30))
            t.fuel = .01
            finish(g)
            self.assertTrue(g.own(f.FISH))
            self.assertFalse(g.own(f.GRILLED))

    def test_premium_fish_is_worth_double(self):
        g = clearing()
        t = g.tile(31,30)
        t.obj,t.fuel = 35,70.
        g.inventory = {f.SILVER:1}
        self.assertFalse(quickbar.reason_for(g,(31,30),"grill"))
        self.assertTrue(quickbar.run(frontend(g),"grill",(31,30)))
        finish(g)
        self.assertEqual(g.inventory[f.GRILLED],2)
        self.assertFalse(g.own(f.SILVER))

    def test_field_sowing_watering_and_withered_harvest(self):
        g = clearing()
        p = (31,30)
        t = g.tile(*p)
        t.obj,t.fallow = 38,True
        g.waterskin,g.stored_water = True,1
        g.inventory = {f.FRUIT:1}
        self.assertTrue(g.request("sow",p))
        finish(g)
        self.assertFalse(t.fallow)
        self.assertTrue(g.request("water",p))
        finish(g)
        self.assertEqual(g.stored_water,0)
        self.assertLess(t.crop,81)
        self.assertFalse(g.request("harvest",p))
        t.crop = 0
        botany.start(g,p,.93)
        self.assertTrue(g.request("harvest",p))
        finish(g)
        self.assertTrue(t.fallow)
        self.assertTrue(g.own(f.DRY))

    def test_target_cycle_hysteresis_and_lost_target(self):
        g = clearing()
        a = frontend(g)
        g.tile(31,30).obj,g.tile(31,30).fuel = 35,150.
        g.tile(30,31).obj = 26
        p = quickbar.focus(a)[0]
        self.assertEqual(p,(31,30))
        self.assertIn("缺",quickbar.reason_for(g,p,"grill"))
        self.assertEqual(quickbar.focus(a,True)[0],(30,31))
        g.x,g.y = 30,29.34
        self.assertEqual(quickbar.focus(a)[0],(30,31))
        g.x,g.y = 27,27
        self.assertFalse(quickbar.focus(a)[2])


class Forest(TestCase):
    def test_plants_grow_at_distinct_rates_and_preserve_age(self):
        g = clearing()
        p,q = (30,30),(30,31)
        g.tile(*p).obj = 25
        g.flowers.add(q)
        for loc in (p,q):
            botany.start(g,loc,.1)
        botany.advance(g,20.)
        self.assertNotEqual(botany.stage(g,p),botany.stage(g,q))
        for i,age in enumerate((.01,.21,.6,.8,.96)):
            botany.start(g,p,age)
            self.assertEqual(botany.stage(g,p),i)
        self.assertIn(f.DEADWOOD,ecology.stock(g,p))
        self.assertEqual(copy_game(g).plants[p],g.plants[p])

    def test_interrupted_chop_keeps_exact_special_pile(self):
        g,p = clearing(),(31,30)
        g.tile(*p).obj = 26
        botany.start(g,p,.93)
        g.inventory = {C["ROHAXT"]:1}
        self.assertTrue(g.request("chop",p))
        advance(g,lambda:bool(g.job))
        hit(g)
        with patch.object(g.rng,"random",return_value=0):
            advance(g,lambda:p in g.piles)
        g.cancel()
        g = copy_game(g)
        self.assertIn(f.HARDWOOD,g.piles[p])
        self.assertTrue(g.request("gather",p))
        finish(g)
        self.assertTrue(g.own(f.DEADWOOD))
        self.assertTrue(g.own(f.HARDWOOD))
        self.assertNotIn(p,g.piles)
        self.assertFalse(g.request("gather",p))

    def test_withered_partial_tree_keeps_remaining_count(self):
        g,p = clearing(),(30,30)
        g.tile(*p).obj = 26
        botany.start(g,p,.89999)
        g.patches[p] = ecology.Patch((143,149),0.,0.,1)
        botany.advance(g,5.)
        self.assertEqual(ecology.stock(g,p),(f.DEADWOOD,f.DRY))
        self.assertEqual(ecology.wait(g,p),0)

    def test_partial_stock_survives_night_and_cancellation(self):
        g,p = clearing(),(30,30)
        g.patches[p] = ecology.Patch((143,145,149),0.,0.,1)
        g.request("search",p)
        finish(g)
        g.day += 1
        g = copy_game(g)
        self.assertTrue(g.request("search",p))
        g.update(.1)
        g.cancel()
        self.assertEqual(ecology.stock(g,p),(145,149))
        self.assertEqual(ecology.wait(g,p),0)

    def test_difficulty_controls_speed_window_and_rare_roll(self):
        g = clearing()
        speeds = []
        for level in range(4):
            g.job = Job("fish",g.position,5,level=level)
            g.job.elapsed = 1.7
            start = rhythm.cursor(g)[0]
            g.job.elapsed += .1
            speeds.append(rhythm.cursor(g)[0]-start)
            if level:
                self.assertLess(rhythm.zones(g.job)[1],last)
            last = rhythm.zones(g.job)[1]
        self.assertEqual(speeds,sorted(set(speeds)))
        hit(g)
        with patch.object(g.rng,"random",return_value=.24):
            g.complete()
        self.assertTrue(g.own(f.PEARL))
        self.assertTrue(g.own(f.SILVER))
        self.assertGreater(g.inventory[f.FISH],3)

    def test_daylight_and_weather_keys(self):
        g = clearing()
        self.assertEqual(soundtrack.scene(g),("dawn",""))
        g.minute = 400
        self.assertEqual(soundtrack.scene(g),("day",""))
        g.minute = seasons.YEAR[g.season].sunset
        self.assertEqual(soundtrack.scene(g)[0],"dusk")
        g.day,g.minute = 3,830
        self.assertEqual(soundtrack.scene(g),("night","rain"))
