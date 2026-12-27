import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from intake import tick


class IntakeTest(unittest.TestCase):
    def test_stable_and_restart(self):
        with TemporaryDirectory() as td:
            folder = Path(td)
            f = folder / "123.mov"
            f.write_bytes(b"1")
            run = Mock()
            state = {}

            def poll(**options):
                return tick(state, folder, {"123"}, run, **options)

            self.assertEqual(poll(), "settling")
            f.write_bytes(b"123")
            self.assertEqual(poll(), "settling")
            self.assertEqual(poll(free=1), "low disk")
            self.assertEqual(poll(), "complete")
            self.assertEqual(poll(), "complete")
            run.assert_called_once()
            (folder / "123.mp4").write_bytes(b"1")
            self.assertEqual(poll(), "duplicate")
            self.assertEqual(run.call_count, 1)

    def test_failure_retry_and_no_auto_approval(self):
        with TemporaryDirectory() as td:
            folder = Path(td)
            f = folder / "123.mov"
            f.write_bytes(b"1")
            run = Mock(side_effect=OSError())
            state = {}
            self.assertEqual(tick(state, folder, set(), run), "unverified game")
            for _ in range(5):
                tick(state, folder, {"123"}, run)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(state["status"], "blocked")

    def test_bundle_across_restart(self):
        from intake import notify
        import json

        emit = Mock()
        state = {}
        for status in ("waiting", "low disk", "low disk", "complete", "complete"):
            notify(state, status, emit)
            state = json.loads(json.dumps(state))
        self.assertEqual(emit.call_count, 2)

    def test_interruption_and_changed_input(self):
        with TemporaryDirectory() as td:
            folder = Path(td)
            f = folder / "123.mov"
            f.write_bytes(b"1")
            state = {}

            def poll(run):
                return tick(state, folder, {"123"}, run, free=10**10)

            self.assertEqual(poll(None), "settling")
            with self.assertRaises(KeyboardInterrupt):
                poll(Mock(side_effect=KeyboardInterrupt))
            self.assertEqual(poll(lambda: f.write_bytes(b"new")), "settling")
            self.assertEqual(poll(None), "settling")
            self.assertEqual(poll(Mock()), "complete")
