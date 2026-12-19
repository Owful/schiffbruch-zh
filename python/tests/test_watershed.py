"""The same elevation is used by the traveller, the map and the water."""
from pathlib import Path
import tempfile
import unittest

from stillshore import chart, terrain
from stillshore.model import Game, Tile


class WatershedTests(unittest.TestCase):
    def test_no_uphill_edges_and_real_outlet(self):
        for seed in range(32):
            game = Game(seed)
            river = [tuple(p) for p in game.river]
            self.assertEqual(len(set(river)), len(river))
            self.assertGreaterEqual(game.elevation(*river[0]), 2)
            self.assertEqual(game.elevation(*river[-1]), 0)
            self.assertTrue(any(game.tile(*p).kind for p in river[:6]))
            for p, q in zip(river, river[1:]):
                self.assertTrue(game.walkable(*p, explored=False))
                self.assertTrue(game.freshwater(game.tile(*p)))
                x, y = p
                dx, dy = q[0]-x, q[1]-y
                self.assertEqual(terrain.DIRECTIONS[terrain.flow(game.tile(*p))[1]], (dx, dy))
                self.assertEqual(terrain.DIRECTIONS[terrain.flow(game.tile(*q))[0]], (-dx, -dy))
                heights = [game.elevation(x+k*dx/4, y+k*dy/4) for k in range(5)]
                self.assertEqual(heights, sorted(heights, reverse=True), (seed, p))
            outlet = tuple(2*b-a for a, b in zip(river[-2], river[-1]))
            self.assertIn(outlet, terrain.open_sea(game))
            self.assertEqual(game.tile(*outlet).obj, 0)
            self.assertEqual(game.tile(*river[-1]).cache, -1)
            self.assertTrue(any(t.art == 4 and not t.kind and t.obj == -1
                                for col in game.tiles for t in col))

    def test_terrain_and_stream_repeat_for_same_seed(self):
        a, b = Game(19), Game(19)
        self.assertEqual(a.tiles, b.tiles)
        self.assertEqual(a.river, b.river)
        self.assertEqual(a.rng.getstate(), b.rng.getstate())
        self.assertNotEqual(a.river, Game(20).river)

    def test_interior_is_not_fixed_to_the_coast(self):
        centers = set()
        for seed in range(20):
            game = Game(seed)
            centers.add(game.tile(30, 30).height)
        self.assertTrue({1, 2} <= centers)

    def test_animation_matches_both_directions_of_each_bend(self):
        for incoming, outgoing, obj in ((0, 2, 5), (1, 3, 6), (0, 3, 7),
                                        (1, 2, 8), (0, 1, 9), (3, 2, 10)):
            self.assertEqual(terrain.river_tile(0, incoming, outgoing), (obj, False))
            self.assertEqual(terrain.river_tile(0, outgoing, incoming), (obj, True))
        for direction, kind in enumerate((2, 1, 4, 3)):
            self.assertEqual(terrain.river_tile(kind, (direction+2) % 4, direction), (kind, False))

    def test_rendered_outlet_stops_at_unseen_or_unconnected_tile(self):
        game = Game(42)
        game.tiles[30][30] = Tile(art=4, obj=5, seen=True)
        game.tiles[31][30] = Tile(art=4, obj=5, seen=False)
        def end():
            return chart.stream_arc(game, 30, 30, 100, 50)[-1]
        self.assertEqual(end(), (100, 50))
        game.tile(31, 30).seen = True
        self.assertEqual(end(), chart.stream_arc(game, 31, 30, 110, 55)[0])
        game.tile(31, 30).obj = 6
        self.assertEqual(end(), (100, 50))

    def test_loading_old_animation_flags_preserves_the_island(self):
        game = Game(19)
        expected = Game(19)
        for p in game.river:
            t = game.tile(*p)
            t.reverse = not t.reverse
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journey.json"
            game.save(path)
            original = path.read_bytes()
            restored = Game.load(path)
            self.assertEqual(original, path.read_bytes())
        self.assertEqual(expected.tiles, restored.tiles)
        self.assertEqual(game.river, restored.river)
        self.assertEqual(game.rng.getstate(), restored.rng.getstate())
