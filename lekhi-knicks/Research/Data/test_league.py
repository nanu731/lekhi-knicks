"""Cross-check each NY game against the earlier per-game implementation."""

import json
import unittest
from collections import Counter
from itertools import permutations
from study000 import SOURCE, OUT, read

try:
    import numpy as np
except ImportError:
    np = None
if np is not None:
    import league_review as league


def legacy(counts):
    data = {k: Counter(counts.get(k, {})) for k in league.TARGETS}

    def arm(k, name, pos, neg):
        c = data[k]
        a = c[name + " " + pos]
        return [a, a + c[name + " " + neg]]

    def arms(k, a, b, pos, neg):
        return arm(k, a, pos, neg) + arm(k, b, pos, neg)

    on = data["PD04"]
    pb = data["PD05"]
    ts = data["TS01"]
    subs = data["TS02"]
    repeat = data["TS04"]
    first = arm("TS01", "same fast", "made", "missed")
    slow = arm("TS01", "same later", "made", "missed")
    return {
        "PD01_pool": arms("PD01", "after miss", "after make", "next 3", "next 2"),
        "PD02": arms("PD02", "same fast", "same later", "made", "missed"),
        "PD03": arms("PD03", "drive", "other", "blocked", "unblocked"),
        "PD04": [
            on["on teammate"],
            on["on teammate"] + on["on Hart"] + on["on other"],
            on["off teammate"],
            on["off teammate"] + on["off other"],
        ],
        "PD05": [pb["assists"], sum(pb.values()), 0, 0],
        "TS01": [
            first[0] + slow[0],
            first[1] + slow[1],
            ts["teammate made"],
            ts["teammate made"] + ts["teammate missed"],
        ],
        "TS02": [
            subs["second made"],
            subs["paired"],
            subs["first made"],
            subs["paired"],
        ],
        "TS03": arms("TS03", "second", "first", "early shot", "no early shot"),
        "TS04": [
            repeat["stint " + s] for s in ("repeat", "adjacent", "expected", "adjacent")
        ],
        "TS05": arms("TS05", "cut", "other", "opponent", "remaining"),
    }


@unittest.skipIf(np is None, "Use the local Anaconda Python for league checks")
class TestLeague(unittest.TestCase):
    def test_permutation(self):
        players = "AABBC"
        full = [sum(x == y for x, y in zip(p, p[1:])) for p in permutations(players)]
        self.assertAlmostEqual(sum(full) / len(full), league.repeats(players)[2])

    def test_missing_common_support(self):
        self.assertEqual(
            league.matched({1: [2, 3, 1, 2], 2: [1, 4, 0, 0]}), [2, 3, 1.5]
        )

    def test_period_censoring(self):
        r = dict(clock_display_value="0:06")
        self.assertIsNone(league.early([r], 0, "1", 7))
        self.assertFalse(league.early([r], 0, "1", 6))

    def test_substitution_breaks_trigger(self):
        from test_screen import attempt

        rows = [
            attempt("3:40"),
            dict(
                attempt("3:20"),
                is_substitution="true",
                is_field_goal="false",
                sub_in_player_id="X",
                sub_out_player_id=league.BRIDGES,
            ),
            attempt("2:00"),
        ]
        for r in rows:
            r.update(
                team_id=league.NY,
                assist_player_id="",
                is_turnover="false",
                is_rebound="false",
            )
        data = league.extract(rows, league.NY, None)
        self.assertNotIn(("PD01_pool", league.BRIDGES), data)

    @unittest.skipUnless(
        (OUT / "comparisons.json").is_file(), "Local snapshot required"
    )
    def test_all_ten_by_game(self):
        games = json.loads((OUT / "comparisons.json").read_text())["games"]
        self.assertEqual(len(games), 29)
        for gid, ref in games.items():
            rows = read(SOURCE / "games" / (gid + ".csv"))
            roster = league.rotation(
                rows, (rows[0]["home_team_id"], rows[0]["away_team_id"])
            )
            self.assertEqual(roster is None, ref["conflict"])
            actual = league.extract(rows, league.NY, roster)
            for k, expected in legacy(ref["counts"]).items():
                with self.subTest(game=gid, study=k):
                    np.testing.assert_allclose(
                        actual[k, league.TARGETS[k[:4]]], expected
                    )
                    if k == "PD01_pool":
                        a, b, c, d = expected
                        eq = [a / b - c / d, 1, 0, 0] if b * d else [0] * 4
                        np.testing.assert_allclose(actual["PD01", league.BRIDGES], eq)
