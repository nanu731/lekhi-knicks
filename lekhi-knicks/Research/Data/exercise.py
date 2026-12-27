from pathlib import Path
import tempfile
import subprocess
from local_film import observation, match, locate
from film_pairs import window, export

with tempfile.TemporaryDirectory() as td:
    path = Path(td)

    def swift(name, *args):
        return subprocess.check_output(
            ["swift", str(Path(__file__).resolve().with_name(name)), *args],
            text=True,
            cwd=path,
            timeout=120,
        )

    src = path / "sim.mov"
    swift("fixture.swift", src, "create")
    rows = [observation(x) for x in swift("clocks.swift", src).splitlines()]
    runs = match(rows)
    assert len(rows) == 42 and not any(rows[28:30]) and rows[38][2] == 12.5
    assert locate(runs, "5", "4:16") == ("clock candidate", 34)
    bounds = window(runs, dict(period="2", clock="9:35", start=""))
    assert bounds == (6, 30), bounds
    clip = path / "candidate.mov"
    export(src, clip, bounds)
    dur = float(swift("fixture.swift", clip))
    assert abs(dur - 24) < 0.1
    print(
        "Synthetic only",
        len(rows),
        "samples",
        bounds,
        "duration",
        dur,
        "bytes",
        clip.stat().st_size,
    )

    masked = "123456789abcdeffedcb.mov"
    swift("mask.swift", clip, masked, "6", "0.25")
    stripped = swift("clocks.swift", path / masked).splitlines()
    assert len(stripped) == 6 and not any(observation(line) for line in stripped)
    print("Synthetic masked prefix", len(stripped), "seconds, no clock visible to OCR")
