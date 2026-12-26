"""One-button fishing from the bank and in the water."""
from types import SimpleNamespace
from unittest import TestCase

from test_island_life import at_water, copy_game, finish
from test_seasons import advance
from stillshore import ecology, fishing, fishtrack as track, forage, waters
from stillshore.model import Job, LAKE


def follow(j,delay=0.):
    return track.target(j,j.elapsed-delay)>j.duel["cursor"]+.09*j.duel["velocity"]


class Gauge(TestCase):
    def lake(self):
        g = at_water(LAKE)
        self.assertTrue(g.request("scoop"))
        advance(g,lambda:track.active(g.job))
        return g

    def test_progress_grace_loss_and_recovery(self):
        g = self.lake()
        j = g.job
        while j.elapsed<2.:
            g.pulling = follow(j)
            g.update(.04)
        d = j.duel
        earned = d["progress"]
        self.assertGreater(earned,.18)
        # Lose the fish for a moment, then deliberately stay at the edge.
        g.pulling = track.target(j)<.5
        d["cursor"] = float(g.pulling)
        d["velocity"] = 0.
        for _ in range(4):
            g.update(.04)
        self.assertAlmostEqual(d["progress"],earned)
        for _ in range(8):
            g.update(.04)
        self.assertGreater(earned-d["progress"],.065)
        other = copy_game(g)
        self.assertFalse(other.pulling)
        self.assertEqual(g.job.duel,other.job.duel)
        for game in (g,other):
            while not game.job.duel["resolved"]:
                game.pulling = follow(game.job)
                game.update(.04)
            self.assertEqual(game.job.duel["progress"],1.)
            self.assertGreater(game.job.grade,0)
        self.assertEqual(g.job.duel,other.job.duel)
        g = copy_game(other)
        self.assertTrue(g.request("ashore"))
        amount = g.inventory[forage.FISH]
        finish(g)
        self.assertEqual(g.inventory[forage.FISH],amount)

    def test_off_target_drain_by_time_distance_and_water(self):
        from unittest.mock import patch
        # A stationary fish isolates the loss curve from the route and steering.
        def measure(name,level,gap,dt=.04):
            g = SimpleNamespace(seed=42,day=1,search_count=0,audio_events=[],pulling=False)
            j = Job(name,(28,27),1.,level=level)
            fishing.setup(g,j)
            j.elapsed = track.limits(j)[0]
            d = j.duel
            d.update(cursor=0.,progress=.90)
            with patch.object(track,"target",return_value=gap*track.WINDOW[level]):
                for _ in range(round(1.2/dt)):
                    j.elapsed += dt
                    fishing.tick(g,j,dt)
            self.assertFalse(d["resolved"])
            return .90-d["progress"]

        for name,level in (("fish",0),("scoop",1),("fish",2),("scoop",3)):
            far = measure(name,level,2.)
            self.assertGreater(far,.28)
            self.assertLess(far,.37)
            self.assertLess(measure(name,level,1.05),far*.6)
            self.assertAlmostEqual(far,measure(name,level,2.,.1),delta=.001)
        self.assertGreater(measure("scoop",3,2.),measure("scoop",1,2.))

    def test_zero_progress_ends_fight_immediately_and_only_once(self):
        g = self.lake()
        j = g.job
        j.elapsed = track.limits(j)[0]+.5
        j.duel.update(cursor=0.,progress=.005,away=.4)
        g.pulling = False
        g.update(.05)
        self.assertEqual(j.duel["progress"],0.)
        self.assertTrue(j.duel["resolved"])
        self.assertEqual(j.grade,0)
        other = copy_game(g)
        finish(other)
        self.assertFalse(other.own(forage.FISH))
        self.assertIn(j.target,other.fish_gone)

    def test_escape_and_retry_keep_the_same_fish(self):
        g = self.lake()
        p = g.job.target
        path = [track.target(g.job,t) for t in (1.,2.,3.)]
        finish(g)
        self.assertNotIn(p,waters.fish(g))
        self.assertAlmostEqual(g.fish_gone[p]-ecology.now(g),10)
        g = copy_game(g)
        for _ in range(40):
            g.update(.1)
        self.assertTrue(g.request("scoop",p))
        self.assertEqual([track.target(g.job,t) for t in (1.,2.,3.)],path)

    def test_impossible_state_rejected(self):
        g = self.lake()
        for k,v in (("cursor",1.01),("velocity",2.),("progress",1.),("centre",12.),("resolved",True)):
            old = g.job.duel[k]
            g.job.duel[k] = v
            with self.assertRaises(ValueError):
                fishing.validate(g.job)
            g.job.duel[k] = old

    def test_nothing_or_holding_never_wins_and_water_difficulty_scales(self):
        for name,level in (("fish",0),("fish",2),("fish",3),("scoop",1),("scoop",3)):
            for seed in range(8):
                g = SimpleNamespace(seed=seed,day=2,search_count=12,audio_events=[])
                for style in ("idle","hold","middle","follow"):
                    j = Job(name,(27,28),1.,level=level)
                    fishing.setup(g,j)
                    while not j.duel["resolved"]:
                        d = j.duel
                        g.pulling = (follow(j,.14) if style=="follow" else
                                     d["cursor"]+.09*d["velocity"]<.5 if style=="middle" else style=="hold")
                        j.elapsed += .04
                        fishing.tick(g,j,.04)
                    self.assertEqual(bool(j.grade),style=="follow",(style,name,level,seed))
                    fishing.validate(j)

    def test_rod_cannot_pay_twice_during_landing(self):
        from test_tides import Fishing
        g = Fishing().cast()
        while not g.job.duel["resolved"]:
            g.pulling = follow(g.job)
            g.update(.04)
        g = copy_game(g)
        g.cancel()
        g.cancel()
        self.assertEqual(g.inventory[forage.FISH],3)
