"""Journey-level checks for the channel, the catch and live branches."""
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase
import math
import pygame as pg

from test_island_life import copy_game, finish
from test_shore_update import clearing
from stillshore import botany, cinematics, ecology, fishing, handfish, rescue, rhythm, sailboat, shake, voyage
from stillshore.model import C, Game, Job


class Approach(TestCase):
    def test_all_four_headings_survive_the_collision_and_skip(self):
        directions = set()
        for seed in (0,3,4,5):
            g = Game(seed)
            before,after = (cinematics.intro_frame(g,t) for t in (0,2.9))
            heading = tuple(1 if b>a else -1 for a,b in zip(before['ship'],after['ship']))
            directions.add(heading)
            self.assertEqual(heading,before['heading'])
            self.assertEqual(heading,cinematics.intro_frame(g,4.45)['heading'])
            moving = sailboat.frame(heading,2)
            # Only the trailing wake, excluding the bow spray alongside the hull.
            colors = [pg.Color(c) for c in sailboat.WAKE]
            trail = [(x-sailboat.PIVOT[0],y-sailboat.PIVOT[1])
                     for x in range(moving.get_width()) for y in range(moving.get_height())
                     if moving.get_at((x,y)) in colors]
            self.assertTrue(trail)
            self.assertTrue(all(x*heading[0]+2*y*heading[1]<0 for x,y in trail))
            g.finish_intro()
            self.assertEqual(g.tile(*g.intro_wreck).reverse,heading[0]!=heading[1])
        self.assertEqual(len(directions),4)


class Branches(TestCase):
    def orchard(self):
        g = clearing()
        p = g.position
        g.tile(*p).obj = 26
        g.cultivars[p] = "野果树"
        botany.start(g,p,.5)
        self.assertTrue(g.request("search"))
        return g

    def test_beat_is_single_use_and_miss_does_not_end_the_search(self):
        g = self.orchard()
        before = ecology.stock(g,g.position)
        j = g.job
        j.elapsed = shake.peak(j,0)-shake.window(j)-.05
        rhythm.tap(g)
        j.elapsed = shake.peak(j,0)
        rhythm.tap(g)
        self.assertEqual(j.beats,[-1,0,0])
        g = copy_game(g)
        for i in (1,2):
            g.job.elapsed = shake.peak(g.job,i)
            self.assertAlmostEqual(shake.bend(g.job),(-1)**i)
            rhythm.tap(g)
        self.assertEqual(g.job.beats,[-1,2,2])
        finish(g)
        self.assertEqual(g.journal.loot,dict(Counter(before[:3])))
        self.assertEqual(ecology.stock(g,g.position),before[3:])
        self.assertTrue(g.request("search"))
        self.assertEqual(g.job.beats,[])
        self.assertLess(g.job.duration,3)
        finish(g)
        self.assertEqual(g.journal.loot,dict(Counter(before)))

    def test_cancel_then_perfect_shake(self):
        g = self.orchard()
        stock = ecology.stock(g,g.position)
        g.job.elapsed = shake.peak(g.job,0)
        rhythm.tap(g)
        g.cancel()
        self.assertEqual(ecology.stock(g,g.position),stock)
        self.assertTrue(g.request("search"))
        for i in range(3):
            g.job.elapsed = shake.peak(g.job,i)
            rhythm.tap(g)
        self.assertEqual(shake.quantity(g.job),4)
        finish(g)
        self.assertEqual(g.journal.loot,dict(Counter(stock)))
        self.assertGreater(ecology.wait(g,g.position),0)


class Fish(TestCase):
    def test_no_impossible_runs_with_frame_jitter(self):
        for name,level in (('scoop',3),('scoop',1),('fish',0),('fish',2),('fish',3)):
            for seed in range(20):
                g = SimpleNamespace(seed=seed,day=1,search_count=0,audio_events=[])
                j = Job(name,(30,31),3.,level=level)
                fishing.setup(g,j)
                frame = 0
                while fishing.state(j)!='done':
                    if handfish.active(j):
                        j.duel['aim'] = handfish.path(j)
                        if handfish.mode(j)=='gold':
                            handfish.tap(g,j)
                    else:
                        g.pulling = fishing.state(j)=='pull'
                    dt = (.025,.074,.017,.038)[frame%4]
                    j.elapsed += dt
                    fishing.tick(g,j,dt)
                    frame += 1
                self.assertEqual(j.grade,2,(name,level,seed,j.duel))
                if handfish.active(j):
                    self.assertEqual(j.duel['progress'],1.)
                else:
                    self.assertIn('last_evade',j.duel)


class Channel(TestCase):
    def test_watch_smoke_and_two_exchanges(self):
        g = Game(42)
        g.finish_intro()
        g.inventory.update({C['ROHFERNROHR']:1,C['ROHKARTE']:1,147:2})
        for i, (outer,h) in enumerate(rescue.ridges(g)):
            self.assertIsNone(rescue.destination(g))
            g.x,g.y = max(outer,key=lambda p:rescue.metres(g,p))
            g.reveal()
            self.assertTrue(g.request('watch'))
            finish(g)
            g = copy_game(g)
            self.assertEqual(len(g.observations),i+1)
            self.assertTrue(rescue.can_watch(g,g.position))
        self.assertTrue(g.surveyed)
        self.assertTrue(next(cinematics.approaches(g,g.bay)))
        g.x,g.y = g.bay
        g.reveal(7)
        land = rescue.ground(g)
        free = sorted(q for q in land if g.tile(*q).kind==0 and
                      g.tile(*q).obj==-1 and q not in g.finds and q not in g.flowers)
        front = next(p for p in g.neighbors(*g.bay) if p in free)
        rear,sos = [p for p in free if not rescue.in_bay(g,p) and math.dist(p,front)>=6][:2]
        g.tile(*sos).obj = 42
        for n,p in enumerate((front,rear),1):
            t = g.tile(*p)
            t.obj,t.fuel,t.fire_id,t.seen = 35,700,n,True
        g.signal = 85*3600-1
        g.update(.04)
        self.assertEqual(g.signal,85*3600)
        self.assertTrue(g.request("feed",front,mix={147:1}))
        finish(g)
        g = copy_game(g)
        self.assertEqual(g.smoke_source,front)
        self.assertGreater(g.smoke,89)
        self.assertGreater(g.signal,85*3600)
        g.signal = rescue.HAIL
        g.smoke = .02
        g.update(.05)
        self.assertIsNone(g.smoke_source)
        self.assertFalse(rescue.reply(g,rescue.code(g)))
        self.assertTrue(g.request("feed",front,mix={147:1}))
        finish(g)
        self.assertFalse(rescue.missing(g))
        a = SimpleNamespace(game=g,elapsed=0.,buttons=[],back=lambda:setattr(a,"menu",None))
        voyage.open_log(a)
        voyage.replay(a)
        a.elapsed += 5.1
        for bit in rescue.code(g):
            voyage.send(a,bit)
        self.assertEqual(g.signal,rescue.ACK)
        self.assertEqual(len(rescue.code(g)),5)
        second = rescue.code(g)
        a.game = g = copy_game(g)
        self.assertEqual(second,rescue.code(g))
        voyage.send(a,1)
        self.assertEqual(a.answer,[])
        a.elapsed += 7.3
        for i,bit in enumerate(second):
            self.assertEqual(voyage.flash(g,.76+i*1.15),(i,bool(bit)))
            voyage.send(a,1-bit)
        self.assertTrue(a.reply_error)
        self.assertEqual(g.signal,rescue.ACK)
        voyage.key(a,pg.K_SPACE)
        a.elapsed += 6.3
        for bit in second:
            voyage.key(a,pg.K_2 if bit else pg.K_1)
        self.assertIsNone(a.menu)
        self.assertEqual(g.signal,rescue.RESCUED)
        self.assertIsNone(g.smoke_source)
        self.assertTrue(cinematics.start_rescue(g))
        self.assertTrue(rescue.in_bay(g,g.rescue["board_start"]))
