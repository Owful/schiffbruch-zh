"""End-to-end tests for pursuit, the catch, the return and resumed journeys."""
from types import SimpleNamespace
from unittest import TestCase

from test_island_life import at_water, copy_game, finish
from test_seasons import advance
from stillshore import ecology, fishing, forage, handfish as h, rhythm, waters
from stillshore.model import Job, LAKE


def follow(g,seconds):
    j = g.job
    while seconds>0:
        j.duel["aim"] = h.path(j)
        g.update(.04)
        seconds -= .04


class SavedPalm(TestCase):
    """The old free-moving hands remain playable on pre-gauge saves."""
    def start(self,art=LAKE):
        g = at_water(art)
        self.assertTrue(g.request("scoop"))
        advance(g,lambda: bool(g.job))
        h.setup(g,g.job)
        return g

    def test_timeout_returns_at_original_spot_even_after_load(self):
        g = self.start()
        p = g.job.target
        route = [h.path(g.job,t) for t in (1.,3.,6.,10.)]
        self.assertEqual(route,[h.path(copy_game(g).job,t) for t in (1.,3.,6.,10.)])
        finish(g)
        self.assertNotIn(p,waters.fish(g))
        self.assertFalse(g.own(forage.FISH))
        self.assertAlmostEqual(g.fish_gone[p]-ecology.now(g),10)
        g = copy_game(g)
        for _ in range(39):
            g.update(.1)
        self.assertNotIn(p,waters.fish(g))
        g.update(.1)
        self.assertIn(p,waters.fish(g))
        self.assertTrue(g.request("scoop",p))
        self.assertEqual(g.job.target,p)
        self.assertEqual(copy_game(g).job.duel,g.job.duel)

    def test_miss_does_not_reset_progress_and_lift_pays_once(self):
        g = self.start()
        follow(g,3.)
        self.assertFalse(g.request("scoop"))
        earned = g.job.duel["progress"]
        self.assertGreater(earned,0.)
        rhythm.tap(g)
        self.assertEqual(h.mode(g.job),"miss")
        follow(g,.35)
        self.assertEqual(g.job.duel["progress"],earned)
        g = copy_game(g)
        self.assertEqual(h.mode(g.job),"miss")
        follow(g,5.5)
        self.assertEqual(h.mode(g.job),"gold")
        rhythm.tap(g)
        self.assertEqual(g.job.grade,2)
        g = copy_game(g)
        p = g.job.target
        self.assertTrue(g.request("ashore"))
        finish(g)
        self.assertEqual(g.inventory[forage.FISH],2)
        self.assertNotIn(p,waters.fish(g))
        self.assertTrue(g.request("swim",p))
        finish(g)
        self.assertNotIn(p,waters.fish(g))
        g.minute+=120
        self.assertIn(p,waters.fish(g))

    def test_full_progress_still_needs_alignment_and_manual_close(self):
        g = self.start()
        follow(g,7.5)
        d = g.job.duel
        self.assertEqual(d["progress"],1.)
        d["palm"] = 0 if h.path(g.job)>.5 else 1
        rhythm.tap(g)
        self.assertEqual(h.mode(g.job),"miss")
        follow(g,.64)
        d["palm"] = h.path(g.job)+.8*h.radius(g.job)
        self.assertEqual(h.mode(g.job),"close")
        rhythm.tap(g)
        finish(g)
        self.assertEqual(g.inventory[forage.FISH],1)
        g = self.start()
        follow(g,8.)
        finish(g)
        self.assertFalse(g.own(forage.FISH))

    def test_keyboard_at_reaction_delay_all_routes(self):
        for level in (1,3):
            for seed in range(8):
                g = SimpleNamespace(seed=seed,audio_events=[])
                j = Job("scoop",(30,31),1,level=level)
                h.setup(g,j)
                self.assertGreaterEqual(h.span(j),11.5)
                while h.mode(j)!="done":
                    gap = h.path(j,j.elapsed-.2)-j.duel["palm"]
                    h.steer(j,1 if gap>.017 else -1 if gap<-.017 else 0,.04)
                    j.elapsed+=.04
                    fishing.tick(g,j,.04)
                    if h.mode(j)=="gold":
                        h.tap(g,j)
                self.assertEqual(j.grade,2,(level,seed))
                h.validate(j)

    def test_stationary_hands_cannot_win(self):
        for level in (1,3):
            for seed in range(8):
                g = SimpleNamespace(seed=seed,audio_events=[])
                j = Job("scoop",(30,31),1,level=level)
                h.setup(g,j)
                samples = sorted(h.path(j,h.READY+i/90) for i in range(round(90*h.span(j))))
                required = int((6.75 if level==3 else 6.25)*90)
                self.assertTrue(all(b-a>2*h.radius(j) for a,b in zip(samples,samples[required-1:])))

    def test_legacy_hand_cast_finishes_with_original_controls(self):
        g = self.start()
        j = g.job
        j.duel = dict(seed=1420,progress=0.,grip=0.,broken=False,strain=.16)
        j.duration = sum(fishing.phases(j))
        g = copy_game(g)
        self.assertFalse(h.active(g.job))
        while fishing.state(g.job)!="done":
            g.pulling = fishing.state(g.job)=="pull"
            g.update(.04)
        finish(g)
        self.assertTrue(g.own(forage.FISH))

    def test_sea_reserve_includes_whole_pursuit(self):
        g = at_water(1)
        g.stamina = 40
        self.assertFalse(g.request("scoop"))
        self.assertIsNone(g.job)
        g.stamina = 79
        self.assertTrue(g.request("scoop"))
        finish(g)
        self.assertGreater(g.stamina,18)
        self.assertTrue(g.request("ashore"))
        finish(g)
        self.assertGreater(g.stamina,0)
