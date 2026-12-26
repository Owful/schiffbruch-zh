"""Integration checks for the shore, forest and night systems."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from test_seasons import island, advance
from stillshore import ecology, forage as f, garden, hearth, rhythm, scenery, seasons, waters
from stillshore.model import C, Game, LAKE


def copy_game(g):
    with TemporaryDirectory() as d:
        path = Path(d)/"journey.json"
        g.save(path)
        return Game.load(path)


def finish(g):
    advance(g,lambda:not(g.job or g.route or g.queued))


def at_water(art):
    g = island()
    for x in range(30,34):
        for y in range(30,34):
            t = g.tile(x,y)
            t.art,t.obj = art,0 if art==1 else -1
            g.flowers.discard((x,y))
    g.x,g.y = 29,30
    assert g.request("swim",(30,30))
    finish(g)
    return g


def reel(g):
    from stillshore import fishtrack
    j = g.job
    while g.job is j and not j.duel["resolved"]:
        g.pulling = fishtrack.target(j)>j.duel["cursor"]+.09*j.duel["velocity"]
        g.update(.04)
    g.pulling = False
    assert j.grade==2


def hit(g):
    if g.job.beats:
        from stillshore import shake
        for i in range(2):
            g.job.elapsed = shake.peak(g.job,i)
            assert rhythm.tap(g)
        assert g.job.grade==2
        return
    _,aim = rhythm.cursor(g)
    a,b = rhythm.WINDOWS[g.job.name]
    g.job.elapsed = (a+aim*(b-a))*g.job.duration
    assert rhythm.tap(g)
    assert g.job.grade==2


class Forest(unittest.TestCase):
    def test_expiry_empty_and_partial(self):
        g = island()
        p = g.position
        g.flowers.discard(p)
        g.patches[p] = ecology.Patch((145,145),0,600,1)
        self.assertTrue(g.request("search"))
        finish(g)
        self.assertEqual((g.inventory[145],ecology.stock(g,p)),(1,(145,)))
        self.assertEqual(ecology.wait(g,p),0)
        self.assertTrue(g.request("search"))
        g.update(.1)
        g.cancel()
        g = copy_game(g)
        self.assertEqual(ecology.stock(g,p),(145,))
        self.assertEqual(ecology.wait(g,p),0)
        self.assertTrue(g.request("search"))
        finish(g)
        self.assertEqual(ecology.stock(g,p),())
        self.assertTrue(165<=ecology.wait(g,p)<=300)
        self.assertEqual(g.inventory[145],2)
        g.minute += 301
        g.update(.05)
        self.assertEqual(ecology.wait(g,p),0)
        self.assertEqual(ecology.stock(g,p),ecology.initial(g.seed,p,ecology.context(g,p),3))

    def test_site_specific_and_no_camera_rng(self):
        g = island()
        r = g.rng.getstate()
        p = g.position
        self.assertIn(f.COCONUT,ecology.initial(g.seed,p,"椰树",0))
        self.assertIn(f.FRUIT,ecology.initial(g.seed,p,"野果树",0))
        self.assertIn(149,ecology.initial(g.seed,p,"野果树",0))
        self.assertIn((),[ecology.initial(n,p,"花草甸",1) for n in range(14)])
        self.assertEqual(g.rng.getstate(),r)

    def test_shake_consumes_exact_drop_and_grade_persists(self):
        g = island()
        p = g.position
        g.tile(*p).obj = 26
        g.cultivars[p] = "野果树"
        before = ecology.stock(g,p)
        self.assertTrue(g.request("search"))
        hit(g)
        g = copy_game(g)
        self.assertTrue(g.job.attempted)
        g.job.elapsed = .9*g.job.duration
        rhythm.tap(g)
        finish(g)
        self.assertEqual(ecology.stock(g,p),before[3:])
        for i in set(before[:3]):
            self.assertEqual(g.journal.loot[i],before[:3].count(i))
        self.assertEqual(g.request('search'),bool(before[3:]))

    def test_seasonal_regrowth_and_collision(self):
        g = island()
        p = (30,31)
        g.roots[p] = ecology.Root(26,"椰树")
        ecology.advance(g,100.)
        spring = g.roots[p].age
        g.roots[p].age = 0.
        g.start_season = seasons.WINTER
        ecology.advance(g,100.)
        self.assertGreater(spring,3*g.roots[p].age)
        g.finds[p] = f.WOODPILE
        ecology.advance(g,3000.)
        self.assertEqual(g.tile(*p).obj,-1)
        g = copy_game(g)
        g.finds.pop(p)
        ecology.advance(g,.1)
        self.assertEqual(g.tile(*p).obj,26)
        self.assertEqual(ecology.species(g,p),"椰树")
        self.assertGreater(seasons.growth(1,0,29),seasons.growth(3,0,29))

    def test_cut_transplant_and_shovel(self):
        g = island()
        p = g.position
        g.flowers.clear()
        g.tile(*p).obj = 34
        g.inventory[C["ROHAXT"]] = 1
        self.assertFalse(g.request("chop"))
        g.inventory[C["ROHSCHAUFEL"]] = 1
        self.assertFalse(g.request("uproot"))
        self.assertTrue(g.request("chop"))
        finish(g)
        self.assertIn(p,g.roots)
        self.assertTrue(g.request("uproot"))
        finish(g)
        g = copy_game(g)
        self.assertNotIn(p,g.roots)
        self.assertEqual(g.plant.name,"大榕树")
        age = g.plant.progress
        self.assertTrue(g.request("plant",(31,30)))
        with patch.object(g.rng,"randrange",return_value=0):
            finish(g)
        self.assertEqual(g.roots[31,30].age,age)
        self.assertIsNone(g.plant)

    def test_cancel_or_bad_plot_preserves_plant(self):
        g = island()
        g.flowers.clear()
        g.inventory[C["ROHSCHAUFEL"]] = 1
        p = g.position
        g.tile(*p).obj = 29
        g.tile(*p).crop = 55
        self.assertTrue(g.request("uproot"))
        finish(g)
        self.assertGreater(g.plant.progress,0)
        g.tile(29,30).obj = 35
        self.assertFalse(g.request("plant",(29,30)))
        self.assertTrue(g.request("plant",(31,30)))
        g.cancel()
        self.assertTrue(g.plant)
        self.assertGreater(garden.rating(g,(31,30))[0],garden.rating(g,p)[0])
        self.assertTrue(g.request("plant",(31,30)))
        with patch.object(g.rng,"randrange",return_value=99):
            finish(g)
        self.assertIsNone(g.plant)
        self.assertEqual(g.tile(31,30).obj,-1)
        self.assertIn("没能扎根",g.notice)

    def test_wildflowers_and_herbs_move_without_duplication(self):
        g = island()
        g.flowers.clear()
        g.inventory[C["ROHSCHAUFEL"]] = 1
        p = g.position
        q = (31,30)
        for item in (garden.FLOWER,*garden.WILD):
            if item==garden.FLOWER:
                g.flowers.add(p)
            else:
                g.finds[p] = item
            self.assertTrue(g.request("uproot",p))
            finish(g)
            self.assertIsNone(garden.source(g,p))
            self.assertTrue(g.request("plant",q))
            with patch.object(g.rng,"randrange",return_value=0):
                finish(g)
            self.assertEqual(garden.source(g,q).kind,item)
            g.flowers.clear()
            g.finds.clear()


class WaterAndLight(unittest.TestCase):
    def test_fish_grade_and_cooking(self):
        g = island()
        g.inventory[C["ROHANGEL"]] = 1
        g.tile(31,30).art = LAKE
        self.assertTrue(g.request("fish"))
        reel(g)
        finish(g)
        self.assertEqual(g.inventory[f.FISH],3)
        self.assertFalse(g.request("craft",product=f.GRILLED))
        g.tile(30,31).obj,g.tile(30,31).fuel = 35,200
        self.assertTrue(g.request("craft",product=f.GRILLED))
        finish(g)
        self.assertEqual(g.inventory[f.FISH],2)
        self.assertTrue(g.own(f.GRILLED))

    def test_swim_handfish_and_shore(self):
        g = at_water(LAKE)
        self.assertEqual(g.swimming,LAKE)
        self.assertFalse(g.request("build",product=39))
        self.assertTrue(g.request("scoop"))
        advance(g,lambda:bool(g.job))
        p = g.job.target
        reel(g)
        g = copy_game(g)
        finish(g)
        self.assertEqual(g.inventory[f.FISH],2)
        self.assertNotIn(p,waters.fish(g))
        self.assertTrue(g.request("ashore"))
        finish(g)
        self.assertEqual(g.swimming,0)
        self.assertTrue(g.walkable(*g.position))
        self.assertFalse(waters.fish(g))

    def test_swimmer_returns_before_exhaustion(self):
        sea = at_water(1)
        lake = at_water(LAKE)
        for g in (sea,lake):
            g.move_to((32,32))
            finish(g)
        self.assertGreater(100-sea.stamina,3*(100-lake.stamina))
        sea.stamina = 15
        sea.update(.05)
        self.assertTrue(sea.returning)
        sea = copy_game(sea)
        sea.cancel()
        self.assertFalse(sea.keyboard(1,0,.05))
        finish(sea)
        self.assertEqual(sea.swimming,0)
        self.assertFalse(sea.returning)
        self.assertFalse(sea.request("swim",(32,32)))

    def test_no_sleep_on_water(self):
        g = at_water(LAKE)
        g.minute = 899.9
        advance(g,lambda:g.state=="night")
        self.assertFalse(g.swimming)
        self.assertTrue(waters.bank(g,g.position))

    def test_waterline_and_stream(self):
        for seed in (0,1,4,42):
            g = Game(seed)
            maximum = len(g.lake_bed)
            g.start_season = seasons.WINTER
            waters.waterline(g)
            pool = waters.basin(g)
            self.assertTrue(waters.MIN_POOL<=len(pool)<maximum)
            self.assertLessEqual(maximum-len(pool),3)
            g = copy_game(g)
            site = next(iter(g.lake_bed-pool))
            g.tile(*site).obj = 39
            g.start_season = seasons.SPRING
            waters.waterline(g)
            self.assertNotIn(site,waters.basin(g))
            self.assertEqual(g.tile(*site).obj,39)
        self.assertGreater(sum(scenery.section_widths(9,(2,5,4),1)),sum(scenery.section_widths(9,(2,5,4),-2)))

    def test_rain_shrinks_both_glows_and_torch_burns(self):
        g = island()
        t = g.tile(31,30)
        t.obj,t.fuel = 35,640
        sizes = [hearth.fire(t,1,i)[1].get_width() for i in range(3)]
        self.assertGreater(sizes[0],sizes[1])
        self.assertGreater(sizes[1],sizes[2])
        self.assertGreater(hearth.exposure(0),hearth.exposure(1))
        g.inventory.update(f.RECIPES[f.TORCH])
        self.assertTrue(g.request("craft",product=f.TORCH))
        finish(g)
        self.assertFalse(g.request("use",product=f.TORCH))
        g.minute = 825
        self.assertTrue(g.request("use",product=f.TORCH))
        finish(g)
        g = copy_game(g)
        self.assertEqual(g.torch,120)
        g.day = 3
        g.update(.1)
        self.assertLess(g.torch,119.9)



class Controls(unittest.TestCase):
    def test_fish_and_move_mode_clicks(self):
        import pygame as pg
        from stillshore.app import App
        with TemporaryDirectory() as d:
            a = App(d,42)
            g = at_water(LAKE)
            a.enter_journey(g)
            a.frame_dt = .04
            a.pointer = lambda:(0,0)
            def draw():
                a.buttons.clear()
                a.draw_world()
                a.draw_panel()
            def click(pos):
                a.pointer = lambda:pos
                a.event(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1))
            draw()
            rect,p = a.fish_hits[0]
            click(rect.center)
            advance(g,lambda:bool(g.job))
            self.assertEqual((g.job.name,g.job.target),("scoop",p))
            from stillshore import fishtrack
            j = g.job
            self.assertTrue(fishtrack.active(j))
            advance(g,lambda:j.elapsed>1.25)
            draw()
            click((665,600))
            self.assertIs(a.reel_mouse,j)
            self.assertTrue(g.pulling)
            g.update(.08)
            a.event(pg.event.Event(pg.MOUSEBUTTONUP,button=1))
            self.assertIsNone(a.reel_mouse)
            self.assertFalse(g.pulling)
            draw()
            click((408,380))
            self.assertIs(a.reel_mouse,j)
            a.event(pg.event.Event(pg.WINDOWFOCUSLOST))
            self.assertFalse(g.pulling)
            self.assertIsNone(a.reel_mouse)
            a.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
            while not j.duel["resolved"]:
                if (fishtrack.target(j)>j.duel["cursor"]+.09*j.duel["velocity"])!=g.pulling:
                    if g.pulling:
                        a.event(pg.event.Event(pg.MOUSEBUTTONUP,button=1))
                    else:
                        click((408,380))
                g.update(.04)
            self.assertEqual(j.grade,2)
            finish(g)
            self.assertEqual(g.inventory[f.FISH],2)
            a.shortcut(pg.K_e)
            finish(g)
            self.assertFalse(g.swimming)
            g.inventory[C["ROHSCHAUFEL"]] = 1
            g.tile(*g.position).obj = 29
            a.selected = g.position
            draw()
            click((1170,510))
            self.assertTrue(a.transplant)
            px,py = a.to_screen(*g.bush_root(*g.position))
            click((round(px),round(py-3)))
            self.assertIsNone(g.job)
            for _ in range(12):
                draw()
            self.assertEqual(a.actionbar.entries[0].key,"uproot")
            click((53,680))
            finish(g)
            self.assertEqual(g.plant.kind,29)

    def test_night_radius_reacts_to_rain(self):
        from stillshore.app import App
        with TemporaryDirectory() as d:
            a = App(d,42)
            g = island()
            g.minute = 840
            g.tile(31,30).obj,g.tile(31,30).fuel = 35,790
            a.enter_journey(g)
            a.pointer = lambda:(0,0)
            a.frame_dt = .04
            a.draw_world()
            with patch.object(a.light,"emitter",wraps=a.light.emitter) as emit:
                sizes = []
                for day in (1,3,5,6):
                    g.day = day
                    a.draw_world()
                    sizes.append(next(c.args[2] for c in emit.call_args_list if c.args[0]=="fire"))
                    emit.reset_mock()
                self.assertGreater(sizes[0],sizes[1])
                self.assertGreater(sizes[1],sizes[2])
                self.assertEqual(sizes[0],sizes[3])
