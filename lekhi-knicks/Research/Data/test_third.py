import unittest
from collections import Counter
import third_series as a


class FrozenScreens(unittest.TestCase):
    def test_location(self):
        for x, y, w in [
            (3, 9, "low"),
            (47, 9, "high"),
            (0, 10, "arc"),
            (51, 4, "unknown"),
            ("", 0, "unknown"),
        ]:
            self.assertEqual(
                a.zone(dict(coordinate_x_raw=str(x), coordinate_y_raw=str(y))), w
            )

    def test_variation(self):
        self.assertIsNone(a.variation([0] * 3, [1] * 3))
        self.assertEqual(a.variation([0, 1, 0], [1, 0, 0]), 1)

    def test_overlap(self):
        self.assertEqual(a.common({1: (4, 5), 2: (0, 5)}, {1: (0, 2)}), [2, 0.8])
        self.assertEqual(a.common({1: (4, 5)}, {}), [0, None])

    def test_no_support(self):
        result = a.screen([[0, 0, 0, 1]] * 2, ["A", "B"])
        self.assertIsNone(result["gap"])
        self.assertFalse(result["interval"])

    def test_exclusion(self):
        result = a.screen([[1, 1, 0, 1], [1, 1, 0, 1], [0, 1, 1, 1]], ["A", "A", "B"])
        self.assertEqual(result["omit_opponent"], [-1, 1])

    def test_prior(self):
        self.assertAlmostEqual(a.estimate(Counter()), 0.78)
        self.assertAlmostEqual(a.estimate(Counter(ftm=20, fta=20)), 0.89)

    def test_lineup(self):
        self.assertEqual(a.lineup({a.OG, a.BRIDGES}), "BO")
        self.assertEqual(a.lineup({a.OG, a.BRUNSON}), "on")

    def test_trip(self):
        r = dict(
            sec=10,
            is_foul="false",
            is_field_goal="false",
            is_free_throw="true",
            team_id="x",
            ft_kind="regular",
            ft_trip_id="2",
            ft_attempts="2",
            ft_number="1",
        )
        seq = [dict(sec=10), r, dict(r, ft_number="2")]
        self.assertEqual(a.trip(seq, 0, "y"), 2)
        self.assertEqual(a.trip(seq[:2], 0, "y"), 0)
        for changes in [
            dict(sec=9),
            dict(ft_kind="technical"),
            dict(ft_trip_id="3"),
            dict(is_foul="true"),
        ]:
            self.assertEqual(a.trip(seq[:2] + [dict(seq[2], **changes)], 0, "y"), 0)

    def test_clock_and_control(self):
        shot = dict(is_field_goal="true", team_id="b", score_value="3", sec=12)
        start = dict(sec=20)
        self.assertEqual(a.early([start, shot], 0, "a"), 3)
        self.assertEqual(a.early([start, dict(shot, sec=11)], 0, "a"), 0)
        self.assertEqual(
            a.early(
                [start, dict(shot, is_field_goal="false", is_foul="true"), shot], 0, "a"
            ),
            0,
        )

    def test_no_lookahead(self):
        def game(i):
            return dict(
                names={},
                date=str(i),
                teams=[a.NY, "b"],
                shots={
                    ("b", who): Counter(a=n, m=1)
                    for who, n in zip("abcd", [3, 3, 3, 1 if i < 5 else 20])
                },
            )

        games = [game(i) for i in range(6)]
        self.assertEqual(a.forecast(games)["primary"]["counts"][:2], [9, 29])
        with self.assertRaises(ValueError):
            a.forecast(games + [games[-1]])

    def test_locations_survive_missing_lineup(self):
        from unittest.mock import patch

        row = dict.fromkeys(a.FIELDS, "false")
        row.update(
            away_team_id=a.NY,
            home_team_id="x",
            team_id=a.NY,
            sec=30,
            q=1,
            shooter_player_id=a.HART,
            is_field_goal="true",
            points_attempted="3",
            coordinate_x_raw="24",
            coordinate_y_raw="27",
            home_score="0",
            away_score="0",
        )
        with patch.object(a, "units", return_value=None):
            result = a.process("sample", [row])
        self.assertFalse(result["valid"])
        player = result["p"][a.NY, a.HART]
        self.assertEqual(player["arc"], 1)
        self.assertEqual(player["min"], 0)
        self.assertFalse(result["d"][a.NY])
