import unittest
from opportunities import BRIDGES, bridge_pairs, summarize
from study000 import boundary_checks


def attempt(clock, made="true", period="1", heave="false"):
    return dict(
        game_id="a",
        period_number=period,
        clock_display_value=clock,
        is_field_goal="true",
        shooter_player_id=BRIDGES,
        points_attempted="3",
        is_end_period_heave=heave,
        is_made_shot=made,
        is_substitution="false",
        shot_distance="25",
    )


class TestScreen(unittest.TestCase):
    def test_censor(self):
        for event, reason in [
            (attempt("0:01", heave="true"), "heave or unknown"),
            (attempt("10:00", period="2"), "period end"),
            (
                dict(
                    attempt("2:01"),
                    is_field_goal="false",
                    is_substitution="true",
                    sub_in_player_id="x",
                    sub_out_player_id=BRIDGES,
                ),
                "substitution",
            ),
        ]:
            self.assertEqual(next(bridge_pairs([attempt("3:00"), event]))[2], reason)

    def test_next_attempt_only(self):
        third = attempt("1:00")
        pairs = list(
            bridge_pairs(
                [
                    attempt("3:00"),
                    dict(attempt("2:00"), shooter_player_id="other"),
                    third,
                ]
            )
        )
        self.assertIs(pairs[0][1], third)
        self.assertEqual(pairs[1][2], "period end")
        self.assertIsNone(summarize(pairs)["within_game_difference"])

    def test_conflicting_order(self):
        self.assertEqual(
            next(bridge_pairs([attempt("3:00"), attempt("3:01")]))[2],
            "unknown next attempt",
        )

    def test_split(self):
        a = dict(
            attempt("1:00"),
            id="1",
            type_text="Offensive Foul",
            team_id="18",
            foul_player_id="11",
            is_field_goal="false",
            is_foul="true",
            possession_number="1",
            is_rebound="false",
            is_turnover="false",
            is_jump_ball="false",
            is_free_throw="false",
            offense_team_id="4",
        )
        b = dict(
            a,
            id="2",
            is_foul="false",
            turnover_player_id="11",
            type_text="Offensive Foul Turnover",
            possession_number="2",
        )
        pause = dict(b, id="3", type_text="Challenge")
        for kind in ("Offensive Charge", "Loose Ball Foul"):
            self.assertEqual(
                boundary_checks([dict(a, type_text=kind), pause, b])[
                    "split_foul_turnover"
                ],
                [["1", "2"]],
            )
        self.assertFalse(
            boundary_checks([a, dict(b, turnover_player_id="12")])[
                "split_foul_turnover"
            ]
        )
        self.assertEqual(
            boundary_checks([dict(a, possession_number=""), b])[
                "missing_foul_turnover"
            ],
            [["1", "2"]],
        )
        self.assertEqual(boundary_checks([a, b])["split_foul_turnover"], [["1", "2"]])
        self.assertFalse(
            boundary_checks([a, dict(b, possession_number="1")])["split_foul_turnover"]
        )


class RotationChecks(unittest.TestCase):
    def test_broken_rotation_excluded(self):
        from rotations import lineups

        rows = [
            dict(
                team_id=team,
                is_substitution="true",
                is_field_goal="false",
                sub_out_player_id=team + str(n),
                sub_in_player_id=team + "b" + str(n),
                id=team + str(n),
            )
            for team in ("18", "4")
            for n in range(5)
        ]
        self.assertFalse(lineups(rows)[1])
        states, issues = lineups(rows + [rows[0]])
        self.assertFalse(states)
        self.assertTrue(issues)

    def test_team_rebound_remains_unresolved(self):
        from rotations import control_changes

        a = dict(
            attempt("2:00"),
            id="1",
            team_id="18",
            possession_number="1",
            is_rebound="false",
            offense_team_id="18",
            score_value="0",
            is_made_shot="false",
            is_free_throw="false",
            is_turnover="false",
        )
        b = dict(
            a,
            id="2",
            type_text="Defensive Rebound",
            team_id="4",
            offense_team_id="4",
            possession_number="2",
            is_rebound="true",
            is_field_goal="false",
            is_free_throw="false",
            is_turnover="false",
            rebound_player_id="",
        )
        self.assertEqual(control_changes([a, b])["unresolved"], [["1", "2"]])
        self.assertFalse(
            control_changes([a, dict(b, rebound_player_id="3")])["unresolved"]
        )
