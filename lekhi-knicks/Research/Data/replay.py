"""Replay the frozen Knicks feasibility screens locally. No dispatch or downloads."""

import runpy
import unittest
from pathlib import Path
import test_screen

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_screen)
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit("Screen tests failed")
    for script in (
        "study000.py",
        "opportunities.py",
        "rotations.py",
        "screens.py",
        "cues.py",
        "comparisons.py",
        "local_film.py",
    ):
        runpy.run_path(str(Path(__file__).with_name(script)), run_name="__main__")
