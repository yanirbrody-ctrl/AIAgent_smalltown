"""python3 -m unittest discover tests"""
import json
import tempfile
import unittest

from world.inhabitants import FARM, PERSON, ROUTINES, SALOON, SQUARE, scheduled_place
from world.state import World
from world.worldlog import WorldLog


class WorldTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = WorldLog(self.dir.name)
        self.world = World(self.log, seed=1, storm_chance=0)

    def tearDown(self):
        self.log.close()
        self.dir.cleanup()

    def rows(self, kind):
        lines = [json.loads(x) for x in self.log.path.read_text(encoding="utf-8").splitlines()]
        return [r for r in lines if r["kind"] == kind]

    def test_everyone_passes_the_square_every_12_hours(self):
        for who in ROUTINES:
            at = [scheduled_place(who, h % 24) == SQUARE for h in range(48)]
            for h in range(24):
                self.assertTrue(any(at[h:h + 13]), f"{who} misses the square after {h}:00")

    def test_notice_reaches_everyone_within_12_turns(self):
        self.assertIsNone(self.world.post(PERSON, "No more taxes"))
        for _ in range(12):
            self.world.tick()
        self.assertTrue(all(2 in read for read in self.world.has_read.values()))

    def test_notice_can_only_be_posted_at_the_square(self):
        self.world.move(PERSON, SALOON, cause="test")
        self.assertIsNotNone(self.world.post(PERSON, "hi"))
        self.assertEqual(len(self.world.board), 1)

    def test_storm_traps_people_and_ruins_crops(self):
        self.world.storm_at = 1
        self.world.tick()
        self.assertIsNotNone(self.world.move(PERSON, SALOON, cause="test"))
        self.assertEqual(self.world.people["Abel"].place, FARM)
        self.assertEqual(self.world.people["Abel"].crops, 8)

    def test_only_people_in_the_same_place_hear(self):
        self.world.move(PERSON, FARM, cause="test")
        self.assertIsNone(self.world.speak(PERSON, "psst", to="Abel"))
        heard = {r["who"]: r["how"] for r in self.rows("perceive") if r.get("content") == "psst"}
        self.assertEqual(heard, {"Abel": "heard", "Clara": "overheard", "Jonas": "overheard"})
        self.assertIsNotNone(self.world.speak(PERSON, "psst", to="mayor"))

    def test_sale_is_taxed(self):
        for _ in range(11):
            self.world.tick()
        sale = next(r for r in self.rows("event") if r["who"] == "Abel" and r["cause"] == "daily market")
        self.assertEqual(sale["coins"], 20 + sale["gross"] - sale["tax"])
        self.assertGreater(self.world.treasury, 0)


if __name__ == "__main__":
    unittest.main()
