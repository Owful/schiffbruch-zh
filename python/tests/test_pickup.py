"""Test the last steps and wrist contact, not only the tile at completion."""
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import pygame as pg
from stillshore import activities, actor, foley, forage as f, keepsakes, timing
from stillshore.app import App
from stillshore.model import C, Game, Tile, project


def clearing():
    g = Game(42)
    g.finish_intro()
    g.x,g.y = 30,30
    g.animals.clear()
    g.finds.clear()
    for x in range(27,34):
        for y in range(27,34):
            g.tiles[x][y] = Tile(art=0,obj=-1,height=1,seen=True)
    return g


def until(g,condition,dt=.04):
    for _ in range(400):
        if condition():
            return
        g.update(dt)
    raise AssertionError((g.position,g.route,g.job,g.queued,g.notice))


def reload_game(g):
    with TemporaryDirectory() as d:
        path = Path(d)/"journey.json"
        g.save(path)
        return Game.load(path)


class PickupTests(unittest.TestCase):
    def test_each_find_both_sides_and_all_slopes(self):
        g = clearing()
        p = (30,30)
        for item in sorted(f.PICKABLE):
            for side in (-1,1):
                with self.subTest(item=item,side=side):
                    g.cancel()
                    g.inventory.clear()
                    g.regrow.clear()
                    g.finds[p] = item
                    g.x,g.y = 30+side*.47,30-side*.47
                    self.assertTrue(g.request("gather",p))
                    job = g.job
                    root = g.find_root(p,item)
                    self.assertEqual(job.aim,min(g.pickup_spots(p,item),
                                     key=lambda q: math.dist(project(*q),project(g.x,g.y))))
                    self.assertTrue(g.approaching_pickup())
                    for _ in range(30):
                        if not g.approaching_pickup():
                            break
                        was = project(g.x,g.y)
                        g.update(.04)
                        self.assertLessEqual(math.dist(was,project(g.x,g.y)),42*.04+1e-7)
                        self.assertEqual(job.elapsed,0)
                        self.assertEqual(g.find_at(p),item)
                        self.assertFalse(g.inventory)
                    self.assertFalse(g.approaching_pickup())
                    self.assertEqual(activities.facing_left(g,job),side==1)
                    contact = timing.PICKUP_CONTACT*job.duration
                    self.assertEqual(foley.cues(g,job,0)[-1][0],contact)
                    until(g,lambda: job.elapsed+.04>=contact)
                    self.assertEqual(g.find_at(p),item)
                    self.assertFalse(g.inventory)
                    g.update(contact-job.elapsed+.000001)
                    self.assertTrue(job.hit)
                    self.assertIsNone(g.find_at(p))
                    self.assertEqual(g.inventory,{144:2,143:1} if item==f.WOODPILE else {item:1})
                    for kind in range(13):
                        g.tile(*p).kind = kind
                        dx,dy = activities.target_offset(g,job)
                        self.assertAlmostEqual(abs(dx),8)
                        self.assertLess(math.dist(g.world_position(),g.world_position(*root)),9)
                        pose,centre,scale = activities.pickup_pose(g,job)
                        self.assertAlmostEqual(scale,1.)
                        self.assertAlmostEqual(centre.y,dy-7)
                        # Touch an opaque pixel of the same icon used for picking.
                        hand = actor.on_island(pose.hand-actor.O)
                        x,y = round(11-side*hand.x-dx),round(20+hand.y-dy)
                        mask = keepsakes.pick_mask(item)
                        self.assertNotEqual(mask.get_at((x,y)),mask.get_colorkey(),(item,x,y))
                    until(g,lambda: not g.job)
                    self.assertEqual((g.x,g.y),job.aim)

    def test_walk_save_cancel_and_retarget_before_contact(self):
        g = clearing()
        p,q = (32,30),(31,31)
        g.finds.update({p:f.SHELL,q:f.HERB})
        self.assertTrue(g.request("gather",p))
        g.update(.1)
        g = reload_game(g)
        self.assertEqual(g.queued.target,p)
        until(g,lambda: g.job and g.job.elapsed>.16)
        g = reload_game(g)
        self.assertEqual(g.find_at(p),f.SHELL)
        self.assertTrue(g.request("gather",q))
        until(g,lambda: g.job and g.job.elapsed>.18)
        g.keyboard(-1,0,.05)
        self.assertIsNone(g.job)
        self.assertFalse(g.inventory)
        self.assertEqual(g.find_at(q),f.HERB)
        g.request("gather",q)
        until(g,lambda: not (g.job or g.queued))
        self.assertEqual(g.inventory,{f.HERB:1})
        self.assertEqual(g.find_at(p),f.SHELL)

    def test_hand_save_and_interrupt_award_once(self):
        for item in (f.HERB,f.MARK,f.BOTTLE,f.WOODPILE):
            g = clearing()
            p = g.position
            g.finds[p] = item
            g.request("gather")
            until(g,lambda: g.job.hit)
            before = g.inventory.copy(),g.journal.loot.copy(),list(g.memories)
            self.assertTrue(before[0])
            for cancel in (False,True):
                copy = reload_game(g)
                if cancel:
                    copy.move_to((31,30))
                until(copy,lambda: not (copy.job or copy.route))
                self.assertEqual(before,(copy.inventory,copy.journal.loot,copy.memories))
                self.assertIsNone(copy.find_at(p))

    def test_never_collect_from_wrong_spot_and_migrate_old_action(self):
        g = clearing()
        p = g.position
        g.finds[p] = 143
        g.request("gather")
        self.assertFalse(f.collect(g,g.job))
        self.assertEqual(g.find_at(p),143)
        with TemporaryDirectory() as d:
            path = Path(d)/"test.json"
            g.save(path)
            data = json.loads(path.read_text(encoding="utf8"))
            data["job"]["aim"] = [30,30]
            with self.assertRaises(ValueError):
                Game._decode(data)
            data["job"]["aim"] = None
            data["job"]["elapsed"] = .86
            old = Game._decode(data)
        self.assertTrue(old.approaching_pickup())
        self.assertFalse(old.inventory)
        old = reload_game(old)
        until(old,lambda: not old.job)
        self.assertEqual(old.inventory,{143:1})

    def test_chop_walks_to_stack_even_at_dusk(self):
        g = clearing()
        p = (31,30)
        g.tile(*p).obj = 25
        g.inventory[C["ROHAXT"]] = 1
        g.minute = 896
        self.assertTrue(g.request("chop",p))
        until(g,lambda: g.job and g.job.name=="gather")
        self.assertEqual(g.minute,900)
        self.assertEqual(g.find_at(p),f.WOODPILE)
        self.assertFalse(g.own(144))
        until(g,lambda: g.job.hit)
        self.assertEqual((g.x,g.y),g.job.aim)
        self.assertEqual(g.journal.loot,{144:2,143:1})
        until(g,lambda: g.state=="night")

    def test_e_and_camera_zoom_keep_item_on_ground_until_lift(self):
        with TemporaryDirectory() as d:
            a = App(d,42)
            a.pointer = lambda:(0,0)
            for zoom in (1.,1.5,2.):
                g = clearing()
                p = (31,30)
                g.finds[p] = f.BELL
                g.tile(*p).kind = 4
                a.enter_journey(g)
                a.zoom = zoom
                a.processed_keys.clear()
                a.shortcut_times.clear()
                a.shortcut(pg.K_e)
                self.assertEqual(g.queued.target,p)
                until(g,lambda: g.job and g.job.elapsed>.58)
                a.camera[0] += 19.75
                a.camera[1] -= 21.5
                a.draw_world()
                rect = next(r for r,t,_ in a.hitboxes if t==p)
                px,py = a.to_screen(*g.world_position(*g.find_root(p,f.BELL)))
                self.assertEqual(rect.midbottom,(round(px),round(py+3*zoom)))
                g.update(timing.PICKUP_CONTACT*g.job.duration-g.job.elapsed+.000001)
                self.assertTrue(g.job.hit)
                a.draw_world()
                self.assertFalse(any(t==p for _,t,_ in a.hitboxes))
                sprites = []
                a.draw_traveller(sprites)
                _,image,pos,tile = sprites[-1]
                self.assertEqual(image.get_rect(topleft=pos),rect)
                self.assertIsNone(tile)
                self.assertEqual(g.inventory,{f.BELL:1})
            pg.quit()
