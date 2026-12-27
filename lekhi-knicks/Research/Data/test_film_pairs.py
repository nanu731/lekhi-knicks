import unittest
from film_pairs import window, pick, candidates
from local_film import match
from opportunities import NY, OG


def event(i, q="1", team=NY, pts="2", **kwargs):
    return dict(
        id=str(i),
        period_number=q,
        team_id=team,
        clock_display_value=f"8:{40 - i}",
        points_attempted=pts,
        is_field_goal="true",
        is_made_shot="true",
        is_end_period_heave="false",
        shooter_player_id=OG,
        shot_distance="2",
        is_driving="true",
        block_player_id="",
        is_cutting="false",
        **kwargs,
    )


class FilmPairs(unittest.TestCase):
    def test_no_cross_period(self):
        rows = [event(1, team="5"), event(2, q="2")]
        self.assertEqual([x["study"] for x in candidates(rows)], ["PD03"])

    def test_intervening_event(self):
        rows = [
            event(1, team="5", pts="3"),
            dict(event(2), is_field_goal="false"),
            event(3),
        ]
        x = next(x for x in candidates(rows) if x["study"] == "TS06")
        self.assertEqual((x["group"], x["between"]), ("3 to 2", 1))

    def test_clock(self):
        runs = match([(i, "1", 540 - i) for i in range(55)])
        item = dict(period="1", clock="8:25", start="8:40")
        self.assertEqual(window(runs, item), (15, 41))
        self.assertIsNone(
            window(match([(i, "1", 540 - i) for i in range(22, 55)]), item)
        )
        self.assertIsNone(
            window(match([(i, "1", 540 - i % 55) for i in range(110)]), item)
        )

    def test_duplicate_or_missing_group(self):
        rows = list(candidates([event(1), event(2)]))
        self.assertEqual(len(pick(rows)), 1)

    def test_control_and_cut(self):
        miss = dict(
            event(2),
            is_made_shot="false",
            is_cutting="true",
            is_driving="false",
            block_player_id="8",
        )
        recovery = dict(
            event(3, team="5"),
            is_field_goal="false",
            is_rebound="true",
            is_deadball_rebound="false",
            rebound_player_id="1",
        )
        rows = list(candidates([miss, recovery]))
        self.assertEqual([x["group"] for x in rows], ["other blocked", "cut opponent"])
        recovery["rebound_player_id"] = ""
        self.assertEqual(
            list(candidates([miss, recovery]))[1]["group"], "cut remaining"
        )

    def test_no_unmatched_or_heave(self):
        rows = [
            event(1, team="7"),
            event(2, team="7"),
            dict(event(3), is_end_period_heave="true"),
        ]
        self.assertFalse(any(x["study"] == "TS06" for x in candidates(rows)))

    def test_locked_pairs_do_not_change_when_a_clock_is_missing(self):
        from film_pairs import locked_pairs

        pool = list(candidates([event(1), event(2)]))
        pool[0]["bounds"] = None
        pool[1]["bounds"] = (14, 35)
        saved = [
            dict(r, between=str(r["between"]), selected=str(i == 0))
            for i, r in enumerate(pool)
        ]
        self.assertEqual(locked_pairs(pool, saved), [pool[0]])
        with self.assertRaises(ValueError):
            locked_pairs(pool, [dict(saved[0], clock="1:02"), saved[1]])

    def test_overtime_clock(self):
        from local_film import observation

        self.assertEqual(observation("42.0\tOT 4:06"), (42.0, "5", 246))
        self.assertIsNone(observation("42.0\tOT 8:06"))
        self.assertIsNone(observation("42.0\t4TH OT 4:06"))
