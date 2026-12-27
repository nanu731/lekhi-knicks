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


class FilmReviewTests(unittest.TestCase):
    def test_timing_and_blinding(self):
        from review_film import record
        from unittest.mock import patch

        item = dict(game="1", period="2", clock="1:00", event="3")
        for responses, complete in [
            (["", "unknown"], False),
            (["", "yes", "obstructed", "clip"], False),
            (["", "yes", "visible", "no", "clip"], False),
            (["", "yes", "visible", "yes", "clip", "help", "pass", "", ""], True),
        ]:
            fields = iter(responses)
            with patch("builtins.print"):
                review = record(
                    item, "B", lambda _: next(fields), iter([10, 15]).__next__
                )
            self.assertEqual(review["seconds"], 5)
            self.assertEqual("action" in review, complete)
            self.assertNotIn("outcome", review)
            if complete:
                self.assertEqual(review["alternative"], "unknown")

    def test_pause_and_resume(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import review_film

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            queue = "game,period,clock,event\n" + "".join(
                f"1,2,1:00,{i}\n" for i in range(20)
            )
            (folder / "film_queue.csv").write_text(queue)
            with (
                patch.object(review_film, "OUT", folder),
                patch("sys.argv", ["review_film.py", "A"]),
                patch("builtins.print"),
                patch("builtins.input", return_value="q"),
                patch.object(
                    review_film,
                    "record",
                    side_effect=lambda item, user: dict(item, reviewer=user),
                ),
            ):
                review_film.main()
                first = (folder / "review-A-0.json").read_bytes()
                review_film.main()
                self.assertEqual((folder / "review-A-0.json").read_bytes(), first)
                self.assertTrue((folder / "review-A-1.json").exists())


class CueTests(unittest.TestCase):
    def test_anchor(self):
        from cues import cue

        r = dict(game="401910071", event="1")
        self.assertEqual(cue(r, {})[1], "unlocated")
        self.assertTrue(cue(r, {("401910071", "1"): 12})[0].endswith("&t=4s"))
        with self.assertRaises(ValueError):
            cue(r, {("401910071", "1"): -1})

    def test_period(self):
        from screens import follow

        self.assertIsNone(follow([attempt("0:01"), attempt("11:59", period="2")], 0))


class ClockTests(unittest.TestCase):
    def test_clock_reader(self):
        from local_film import observation

        self.assertEqual(observation("2.0\t1st 09:03"), (2.0, "1", 543))
        self.assertIsNone(observation("2.0\tQ1 10:01 9:01"))
        self.assertIsNone(observation("2.0\tQ1 Q2 9:01"))
        self.assertIsNone(observation("2.0\t11:08"))
        self.assertIsNone(observation("2.0\tQ1 12:32"))

    def test_clock_cuts(self):
        from local_film import match, locate

        run = [(i, "1", 678 - i) for i in range(14)]

        def lookup(data):
            return locate(match(data), "1", "11:08")

        self.assertEqual(lookup(run), ("clock candidate", 10))
        self.assertEqual(lookup(run + run)[0], "ambiguous")
        self.assertEqual(lookup(run[:9] + run[10:])[0], "short or cut")
        self.assertEqual(lookup(run[:9] + run[12:])[0], "unlocated")
        self.assertEqual(lookup(run[:10] + [run[9]] + run[10:])[0], "short or cut")


class ComparisonTests(unittest.TestCase):
    def test_repeat_expectation(self):
        from comparisons import repeat_counts
        from collections import Counter
        import itertools

        ids = "AABC"
        counts = Counter()
        repeat_counts(
            [
                dict(team_id="18", shooter_player_id=i, is_field_goal="true")
                for i in ids
            ],
            counts,
        )
        expected = (
            sum(
                sum(x == y for x, y in zip(p, p[1:]))
                for p in itertools.permutations(ids)
            )
            / 24
        )
        self.assertEqual(counts["expected"], expected)
        self.assertEqual(counts["repeat"], 1)

    def test_transition(self):
        from comparisons import after_board

        start = dict(clock_display_value="1:00")
        end = dict(team_id="4", clock_display_value="0:53", is_field_goal="true")
        self.assertEqual(after_board([start, end], 0), "early shot")
        self.assertEqual(
            after_board([start, dict(end, clock_display_value="0:52")], 0),
            "no early shot",
        )
        stop = dict(end, is_field_goal="false", is_turnover="true")
        self.assertEqual(after_board([start, stop, end], 0), "interrupted")
        for kind in [
            "Kicked Ball",
            "Challenge",
            "Ref-Initiated Review (Overturned)",
            "Delay of Game",
        ]:
            pause = dict(
                stop,
                type_text=kind,
                **{
                    k: "false"
                    for k in "is_turnover is_foul is_rebound is_timeout is_substitution is_jump_ball is_free_throw".split()
                },
            )
            self.assertEqual(after_board([start, pause, end], 0), "interrupted")
        self.assertEqual(
            after_board([dict(start, clock_display_value="0:02")], 0), "short period"
        )


class AutomationChecks(unittest.TestCase):
    def test_stable_inputs_only(self):
        import automatic
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json

        with (
            TemporaryDirectory() as folder,
            patch.object(automatic, "STATUS", Path(folder) / "status.json"),
            patch.object(automatic, "snapshot", return_value="a") as snapshot,
            patch.object(automatic.subprocess, "run") as run,
            patch.object(automatic, "read", return_value=[]),
            patch.object(
                automatic, "outputs", return_value={"test": "first"}
            ) as outputs,
        ):
            run.return_value.returncode = 0
            automatic.main()
            run.assert_not_called()
            automatic.main()
            automatic.main()
            run.assert_called_once()
            self.assertFalse(json.loads(automatic.STATUS.read_text())["promotion"])
            snapshot.return_value = "b"
            automatic.main()
            run.assert_called_once()
            run.return_value.returncode = 1
            run.return_value.stderr = "error"
            with self.assertRaises(RuntimeError):
                automatic.main()
            self.assertEqual(
                json.loads(automatic.STATUS.read_text())["state"], "failed"
            )

            automatic.main()
            with self.assertRaises(RuntimeError):
                automatic.main()
            automatic.main()
            self.assertEqual(run.call_count, 3)
            snapshot.return_value = "c"
            run.return_value.returncode = 0
            automatic.main()
            automatic.main()
            outputs.return_value = {}
            automatic.main()
            self.assertEqual(
                json.loads(automatic.STATUS.read_text())["state"], "pending"
            )

    def test_mixed_period(self):
        from local_film import scopes

        self.assertEqual(
            scopes({"TS02", "TS04", "TS05", "PD05"}), ("TS02", "PD05 TS04 TS05")
        )
