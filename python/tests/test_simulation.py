"""Regression checks for stateful migration behavior, using isolated saves."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from stillshore.model import C, DATA, Game, Job, MATERIALS, RECIPES, project
from stillshore.legacy import import_save


class SimulationTests(unittest.TestCase):
    def world(self):
        game = Game(42)
        game.state = "play"
        for x in range(24, 36):
            for y in range(24, 36):
                tile = game.tile(x, y)
                tile.art, tile.obj, tile.seen, tile.cache = 0, -1, True, -1
        game.x, game.y = 30.0, 30.0
        game.inventory = {item: 30 for item in MATERIALS}
        return game

    def finish(self, game, limit=600):
        for _ in range(limit):
            if not (game.job or game.route or game.queued):
                return
            game.update(.1)
        self.fail("Command failed to complete")

    def test_seeded_generation_and_initial_discovery(self):
        positions = set()
        for seed in range(40):
            game = Game(seed)
            self.assertEqual(sum(t.seen for col in game.tiles for t in col), 9)
            self.assertEqual(sum(t.cache >= 0 for col in game.tiles for t in col), 4)
            positions.add(game.position)
        self.assertGreater(len(positions), 10)

    def test_recipe_ids_follow_original_constants(self):
        self.assertIn(C["ROHLIANE"], MATERIALS)
        self.assertNotIn(C["ROHANGEL"], MATERIALS)
        self.assertEqual(RECIPES[C["ROHANGEL"]][0], {C["ROHAST"]: 1, C["ROHLIANE"]: 1})

    def test_cancel_does_not_consume_materials(self):
        game = self.world()
        before = dict(game.inventory)
        self.assertTrue(game.request("craft", product=C["ROHAXT"]))
        game.update(.1)
        game.cancel()
        self.assertEqual(game.inventory, before)
        self.assertFalse(game.own(C["ROHAXT"]))

    def test_resumed_crafting_consumes_once(self):
        game = self.world()
        game.request("craft", product=C["ROHAXT"])
        game.update(.1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "save.json"
            game.save(path)
            game = Game.load(path)
        self.finish(game)
        self.assertEqual(game.inventory[143], 29)
        self.assertEqual(game.inventory[145], 29)
        self.assertEqual(game.inventory[C["ROHAXT"]], 1)
        self.assertEqual(game.journal.made, [C["ROHAXT"]])

    def test_drinking_waits_for_animation(self):
        game = self.world()
        game.water, game.waterskin, game.stored_water = 40, True, 2
        self.assertTrue(game.request("drink", product=180))
        game.update(.1)
        self.assertLess(game.water, 40)
        self.assertEqual(game.stored_water, 2)
        self.finish(game)
        self.assertEqual(game.stored_water, 1)
        self.assertGreater(game.water, 64)

    def test_paused_construction_resumes_with_remaining_materials(self):
        game = self.world()
        game.inventory = {C["ROHEGGE"]: 1, 143: 1}
        self.assertTrue(game.request("build", product=39))
        self.finish(game)
        tile = game.tile(30, 30)
        self.assertTrue(tile.unfinished)
        remaining = dict(tile.remaining)
        game.inventory.update({item: count for item, count in remaining.items()})
        self.assertTrue(game.request("build"))
        self.finish(game)
        self.assertFalse(tile.unfinished)
        self.assertEqual(tile.obj, 39)
        self.assertIn(39, game.journal.finished)

    def test_fixed_clock_advances_while_idle(self):
        game = self.world()
        for _ in range(40):
            game.update(.1)
        self.assertAlmostEqual(game.minute, 10)

    def test_keyboard_diagonal_speed_and_obstacles(self):
        game = self.world()
        start = project(game.x, game.y)
        game.keyboard(1, 1, .1)
        self.assertAlmostEqual(__import__("math").dist(start, project(game.x, game.y)), 4.2)
        game.x, game.y = 30, 30
        game.tile(31, 30).obj = 25
        for _ in range(20):
            game.keyboard(1, 1, .1)
        self.assertNotEqual(game.position, (31, 30))

    def test_nearby_food_does_not_auto_consume(self):
        game = self.world()
        game.food = 50
        game.tile(31, 30).obj = 29
        game.move_to((31, 30))
        self.finish(game)
        self.assertLess(game.food, 50)
        self.assertNotIn("food", game.journal.events)

    def test_cache_requires_hammer_and_rewards_once(self):
        game = self.world()
        game.tile(31, 30).cache = 3
        self.assertFalse(game.request("open", (31, 30)))
        game.inventory[C["ROHHAMMER"]] = 1
        self.assertTrue(game.request("open", (31, 30)))
        self.finish(game)
        before = dict(game.inventory)
        self.assertEqual(game.tile(31, 30).cache, -1)
        self.assertFalse(game.request("open", (31, 30)))
        self.assertEqual(game.inventory, before)

    def test_independent_fire_fuel(self):
        game = self.world()
        for x, fuel in ((28, 100), (32, 200)):
            game.tile(x, 30).obj, game.tile(x, 30).fuel = 35, fuel
        game.update(.1)
        self.assertAlmostEqual(game.tile(32, 30).fuel - game.tile(28, 30).fuel, 100)

    def test_sleep_walks_to_tent_and_clears_daily_facts(self):
        game = self.world()
        game.tile(32, 30).obj = 39
        game.minute = 720
        for _ in range(100):
            game.update(.1)
            if game.state == "night":
                break
        self.assertEqual(game.state, "night")
        self.assertEqual(game.position, (32, 30))
        game.morning()
        self.assertEqual(game.day, 2)
        self.assertEqual(game.journal.events, [])

    def test_critical_health_pauses_before_death(self):
        game = self.world()
        game.health, game.food = 20, 0
        game.update(.1)
        self.assertEqual(game.state, "critical")
        previous = game.health
        game.update(.1)
        self.assertEqual(game.health, previous)

    def test_legacy_import_preserves_source_and_map(self):
        source = Path(__file__).resolve().parents[2] / "qa-audio/legacy-save.dat"
        if not source.exists():
            self.skipTest("Local private fixture is not distributed")
        before = hashlib.sha256(source.read_bytes()).digest()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "import.json"
            game = import_save(source, path)
            restored = Game.load(path)
            self.assertEqual(game.inventory, restored.inventory)
            self.assertEqual(game.position, restored.position)
            self.assertEqual(sum(t.seen for c in game.tiles for t in c), sum(t.seen for c in restored.tiles for t in c))
        self.assertEqual(before, hashlib.sha256(source.read_bytes()).digest())


if __name__ == "__main__":
    unittest.main()
