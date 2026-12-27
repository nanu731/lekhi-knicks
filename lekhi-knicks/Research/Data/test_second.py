"""Synthetic checks of sequence order, opportunity rules and missing data."""

import unittest
from itertools import permutations

try:
    import numpy
except ImportError:
    numpy = None
if numpy is not None:
    import second_series as ss


def row(clock="6:00", team="N", **kw):
    r = dict.fromkeys(ss.FIELDS, "")
    r.update(
        period_number="1",
        team_id=team,
        clock_display_value=clock,
        is_end_period_heave="false",
        is_deadball_rebound="false",
        is_offensive_rebound="false",
    )
    r.update(kw)
    return r


def shot(p="B", clock="6:00", team="N", points=2, hit=False, **kw):
    return row(
        clock,
        team,
        shooter_player_id=p,
        is_field_goal="true",
        points_attempted=str(points),
        is_made_shot=str(hit).lower(),
        score_value=str(points if hit else 0),
        **kw
    )


@unittest.skipIf(numpy is None, "Use Anaconda for the second-series replay")
class TestSecond(unittest.TestCase):
    def sample(self, rows):
        return ss.screen(rows, "N", "O", True, ss.Counter())

    def test_free_throws_use_points(self):
        def ft(n, hit):
            return row(
                is_free_throw="true",
                shooter_player_id="T",
                ft_kind="regular",
                ft_attempts="2",
                ft_trip_id="a",
                ft_number=str(n),
                is_made_shot="false",
                score_value=str(int(hit)),
                text="makes" if hit else "misses",
                scoring_play=str(hit).lower(),
            )

        a, b = ft(1, False), ft(2, True)
        out = self.sample([a, row(is_substitution="true"), b])
        self.assertEqual(list(out["PD06", "T", False]), [1, 1, 0, 0])
        self.assertNotIn(("PD06", "T", True), out)
        self.assertFalse(self.sample([a, dict(b, text="misses")]))
        self.assertFalse(self.sample([a]))

    def test_floater_distance(self):
        out = self.sample(
            [
                shot(shot_distance="5", is_floater="true", hit=True),
                shot(shot_distance="9"),
                shot(points=3, shot_distance="12"),
            ]
        )
        self.assertEqual(list(out["PD07", "B", False]), [1, 1, 0, 1])
        self.assertEqual(list(out["PD07", "B", True]), [0, 0, 0, 1])

    def test_wait_resets_on_changes(self):
        sub = row(is_substitution="true", sub_in_player_id="C", sub_out_player_id="D")
        out = self.sample([shot()] + [shot("A")] * 4 + [sub, shot(points=3)])
        self.assertNotIn(("PD08", "B", False), out)
        self.assertEqual(list(out["PD08", "B", True]), [1, 1, 0, 0])

    def test_steal_timing(self):
        take = row(
            team="O",
            is_steal="true",
            is_live_ball_turnover="true",
            is_turnover="true",
            steal_player_id="B",
            steal_unit={"B", "A"},
        )
        out = self.sample([take, shot(clock="5:53")])
        self.assertEqual(list(out["PD09", "B", False]), [1, 1, 0, 0])
        self.assertEqual(list(out["PD09", "B", True]), [0, 1, 0, 0])
        self.assertEqual(list(out["PD09", "A", False]), [0, 0, 0, 1])
        lost = dict(take, team_id="N", steal_player_id="X", clock_display_value="5:55")
        self.assertEqual(self.sample([take, lost])["TS08", "", False][0], 1)
        self.assertEqual(
            self.sample([take, row(is_timeout="true"), lost])["TS08", "", False][0], 0
        )

    def test_reciprocity_shuffle(self):
        edges = [("A", "B"), ("B", "A"), ("A", "C"), ("B", "A")]
        v = ss.reverse_edges(edges)["A"]
        self.assertEqual(list(v[:2]), [1, 2])
        avg = numpy.mean(
            [ss.reverse_edges(seq)["A"][:2] for seq in permutations(edges)], axis=0
        )
        numpy.testing.assert_allclose(v[2:], avg)

    def test_next_shot_and_timeout(self):
        a = shot(team="O", hit=True, points=3)
        out = self.sample([a, a, row(is_timeout="true"), shot(hit=True)])
        self.assertEqual(list(out["TS06", "", False]), [0, 1, 0, 0])
        self.assertEqual(list(out["TS10", "", False]), [2, 1, 0, 0])
        self.assertFalse(self.sample([a, dict(shot(), period_number="2")]))

    def test_recovery(self):
        a = shot(team="O", shot_distance="4", block_player_id="B")
        b = row(is_rebound="true", rebound_player_id="X")
        out = self.sample([a, b, a])
        self.assertEqual(list(out["TS07", "", False]), [1, 2, 0, 0])
        self.assertEqual(list(out["TS07", "", True]), [1, 1, 0, 0])

    def test_two_for_one(self):
        a, b, c = (
            shot(clock="0:29"),
            shot(clock="0:13", team="O"),
            shot(clock="0:01", is_end_period_heave="true"),
        )
        out = self.sample([a, b, c])
        self.assertEqual(list(out["TS09", "", False]), [1, 1, 0, 0])
        self.assertEqual(list(out["TS09", "", True]), [0, 1, 0, 0])
        self.assertEqual(self.sample([a, c])["TS09", "", False][0], 0)
