"""Change-triggered local replay. No model, network, allowance or dispatch operations."""

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from study000 import OUT, SOURCE, read
from local_film import INBOX

DATA = Path(__file__).resolve().parent
STATUS = OUT / "automation.json"


def snapshot():
    paths = [
        OUT / "books.json",
        OUT / "anchors.csv",
        SOURCE / "manifest.json",
        SOURCE / "index.csv",
        SOURCE / "season.csv",
    ]
    paths += list(OUT.glob("review-*.json"))
    paths += list((SOURCE / "games").glob("*.csv"))
    paths += list(DATA.glob("*.py")) + [DATA / "clocks.swift"]
    paths += [
        p
        for p in INBOX.glob("*")
        if p.suffix in (".mp4", ".mov", ".m4v") and p.stem.isdecimal()
    ]
    tokens = []
    for p in sorted(paths):
        if p.is_symlink():
            raise ValueError("Symlink in replay inputs")
        if p.exists():
            info = p.stat()
            tokens.append(
                [
                    str(p.relative_to(DATA)),
                    info.st_size,
                    info.st_mtime_ns,
                    info.st_ctime_ns,
                ]
            )
    return hashlib.sha256(json.dumps(tokens).encode()).hexdigest()


def agreement():
    counts = Counter()
    for item in read(OUT / "film_queue.csv"):
        records = []
        for label in ("A", "B"):
            path = OUT / ("review-" + label + "-" + item["event"] + ".json")
            if not path.exists():
                continue
            row = json.loads(path.read_text())
            if row["reviewer"] != label or any(row[k] != v for k, v in item.items()):
                raise ValueError("Review identity mismatch")
            counts[label + " recorded"] += 1
            if (
                row.get("masked") == "yes"
                and row["access"] == "yes"
                and row["lead_in"] == "visible"
            ):
                records.append(row)
        if len(records) == 2:
            counts["both visible and masked"] += 1
            for field in ("cue", "action", "alternative"):
                values = [r.get(field, "").strip().casefold() for r in records]
                key = (
                    "unknown"
                    if any(v in ("", "unknown") for v in values)
                    else "text match"
                    if values[0] == values[1]
                    else "review wording"
                )
                counts[field + " " + key] += 1
    return counts


def save(data):
    temp = STATUS.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    temp.replace(STATUS)


def outputs():
    names = (
        "audit.json",
        "comparisons.json",
        "coverage.json",
        "cues.csv",
        "film_queue.csv",
        "hart_screen.csv",
        "local_cues.csv",
        "opportunities.csv",
        "rotations.json",
        "screens.csv",
    )
    return {
        name: hashlib.sha256((OUT / name).read_bytes()).hexdigest()
        for name in names
        if (OUT / name).is_file()
    }


def main():
    os.umask(0o077)
    old = json.loads(STATUS.read_text()) if STATUS.exists() else {}
    stamp = snapshot()
    if (
        old.get("inputs") == stamp
        and old.get("state") == "processed"
        and old.get("outputs") == outputs()
    ):
        return
    failures = old.get("failures", 0) if old.get("inputs") == stamp else 0
    if old.get("state") == "failed" and failures >= 2:
        return
    if old.get("inputs") != stamp or old.get("state") != "pending":
        save(dict(inputs=stamp, state="pending", failures=failures))
        return
    save(dict(inputs=stamp, state="running"))
    try:
        result = subprocess.run(
            [sys.executable, "-B", str(DATA / "replay.py")],
            cwd=DATA,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode:
            raise RuntimeError(
                result.stderr.splitlines()[-1] if result.stderr else "Replay stopped"
            )
        if snapshot() != stamp:
            save(dict(state="changed during processing"))
            return
        cues = read(OUT / "local_cues.csv")
        save(
            dict(
                inputs=stamp,
                state="processed",
                outputs=outputs(),
                at=int(time.time()),
                clock_status=Counter(r["status"] for r in cues),
                reviews=agreement(),
                pilot_references=len(read(OUT / "film_queue.csv")),
                study_rows=len(read(OUT / "screens.csv")),
                promotion=False,
            )
        )
    except Exception as exc:
        save(
            dict(
                inputs=stamp,
                state="failed",
                failures=failures + 1,
                error=str(exc)[:240],
            )
        )
        raise


if __name__ == "__main__":
    with (OUT / "automatic.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
