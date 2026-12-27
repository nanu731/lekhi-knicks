import unittest
from companion import sessions, start_time


class Tests(unittest.TestCase):
    def test_start_and_overtime(self):
        self.assertEqual(start_time(1, 716, None), 720)
        self.assertEqual(start_time(5, 299, None), 300)
        self.assertEqual(start_time(1, 458, 472), 477)
        self.assertEqual(start_time(1, 450, 453), 458)
        with self.assertRaises(ValueError):
            start_time(2, 500, 300)

    def test_queue(self):
        r = dict(
            game="g",
            period="2",
            clock="7:38",
            event="123",
            study="PD03",
            selected="True",
            group="drive made",
            start="",
            between="0",
        )
        other = dict(r, study="TS06", group="3 to 2", start="7:52", selected="False")
        rows = sessions([r, other, dict(r, event="124", clock="7:38")])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["studies"]["TS06"]["start"], 477)
        self.assertEqual(rows[0]["studies"]["PD03"]["start"], 476)
        self.assertFalse(rows[0]["studies"]["TS06"]["selected"])
        with self.assertRaises(ValueError):
            sessions([r, r])
        with self.assertRaises(ValueError):
            sessions([r, dict(other, clock="7:37")])
