"""Check the same player cels and job clock used by the island renderer."""
import os
import unittest
from tempfile import TemporaryDirectory

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg
from stillshore import actor, activities
from stillshore.app import App
from stillshore.model import Game, Job
from stillshore.timing import STAGE_SECONDS


def pixels(image):
    return pg.image.tobytes(image, "RGBA")


class TravellerTests(unittest.TestCase):
    def test_walk_directions_and_kneeling(self):
        directions = {actor.heading(x,y) for x in (-1,0,1) for y in (-1,0,1) if x or y}
        self.assertEqual(len({pixels(actor.travel(i,0)) for i in directions}), 8)
        for i in directions:
            frames = {pixels(actor.travel(i,k/24,moving=True)) for k in range(13)}
            self.assertGreater(len(frames), 4)
        for n in range(21):
            down = n/20
            p = actor.Pose(down, 2.1*down)
            self.assertLess(abs(p.face.x-p.hip.x), 3)
            self.assertLess(p.face.y, actor.O.y-21)

    def test_jobs_render_without_changing_the_save(self):
        g = Game(42)
        g.finish_intro()
        before = g.position, g.minute, dict(g.inventory)
        for name in sorted(activities.ACTIONS):
            with self.subTest(action=name):
                product = {"craft":146,"build":39,"drink":180}.get(name,-1)
                job = Job(name, g.position, 2., product)
                self.assertIsNone(activities.frame(g, job))
                frames = set()
                for i in range(1,20):
                    job.elapsed = i/10
                    frame = activities.frame(g,job)
                    self.assertGreater(frame.get_bounding_rect().height, 8)
                    frames.add(pixels(frame))
                self.assertGreater(len(frames), 3)
                job.elapsed = 2.
                self.assertIsNone(activities.frame(g,job))
        self.assertEqual(before,(g.position, g.minute, g.inventory))

    def test_build_stage_boundaries_and_supply_pause(self):
        g = Game(42)
        g.finish_intro()
        g.inventory.clear()
        job = Job("build",g.position,STAGE_SECONDS,39,STAGE_SECONDS)
        self.assertIsNone(activities.frame(g,job))
        g._start_build(job)
        self.assertIsNone(g.job)
        g.inventory.update(g.tile(*g.position).remaining)
        g.job = job
        for end in (STAGE_SECONDS,2*STAGE_SECONDS):
            job.elapsed = job.duration
            self.assertEqual(activities.work_clock(g,job), (end, 3*STAGE_SECONDS))
            last = pixels(activities.frame(g,job))
            g._start_build(job)
            self.assertEqual(job.elapsed,0.)
            self.assertEqual(pixels(activities.frame(g,job)), last)
        job.elapsed = job.duration
        self.assertIsNone(activities.frame(g,job))

    def test_projected_feet_stay_on_picked_cell(self):
        with TemporaryDirectory() as folder:
            app = App(folder,42)
            g = app.game
            g.finish_intro()
            app.enter_journey(g)
            for app.zoom in (1.,1.1,1.5,1.9,2.):
                for app.walking in (False,True):
                    app.elapsed = 4.15
                    origin = tuple(round(x) for x in app.to_screen(*g.world_position()))
                    self.assertEqual(app.draw_traveller([]).midbottom, origin)
                    self.assertEqual(app.pick(origin),g.position)
