import unittest
from local_film import match, locate, observation


class Gaps(unittest.TestCase):
    def test_replay_and_timeout(self):
        run = [(i, "2", 599 - i) for i in range(28)]
        self.assertEqual(locate(match(run + [None] + run), "2", "9:35")[0], "ambiguous")
        self.assertNotEqual(
            locate(match(run[:24] + [None] + run[25:]), "2", "9:35")[0],
            "clock candidate",
        )
        self.assertNotEqual(
            locate(match([(i, "2", 575) for i in range(10)]), "2", "9:35")[0],
            "clock candidate",
        )
        for x in ["0\tAD", "0\tQ2 9:35 8:35", "0\tOT 6:00", "0\tQ1 Q3 3:10"]:
            self.assertIsNone(observation(x))
