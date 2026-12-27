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

    def test_horn_needs_unique_continuous_countdown(self):
        from film_pairs import window

        item = dict(period="2", clock="0:0.5", start="")
        final = [(40 + i, "2", 10 - i) for i in range(11)]
        self.assertEqual(window(match(final), item), (31.5, 55.5))
        self.assertIsNone(window(match(final[:-2]), item))
        self.assertIsNone(window(match(final + [None] + final), item))
        self.assertIsNone(window(match(final[:8] + [None] + final[9:]), item))
        self.assertIsNone(window(match(final + [None, (53, "2", 0.3)]), item))
        self.assertIsNone(window(match(final), dict(item, period="3")))
