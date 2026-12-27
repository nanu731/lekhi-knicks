"""Local film indexing. Clock matches are candidates, never labels or web timestamps."""

import csv
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from statistics import median
from study000 import LOCAL, OUT, read, seconds

INBOX = LOCAL / "Film"
READER = Path(__file__).with_name("clocks.swift")
PERIOD = re.compile(r"\b(?:Q\s*([1-4])|([1-4])(?:ST|ND|RD|TH))\b", re.I)
CLOCK = re.compile(r"(?<![\d:])((?:1[012]|0?[0-9]):[0-5]\d(?:\.\d)?)(?![\d:])")


def observation(line):
    at, text = line.split("\t", 1)
    periods = {a or b for a, b in PERIOD.findall(text)}
    if re.search(r"\b(?:OT|1OT|OT1|OVERTIME)\b", text, re.I):
        periods.add("5")
    clocks = {seconds(x) for x in CLOCK.findall(text)}
    if (
        len(periods) != 1
        or len(clocks) != 1
        or max(clocks) > (300 if "5" in periods else 720)
    ):
        return None
    return float(at), periods.pop(), clocks.pop()


def match(observations):
    # Seek five consecutive clock readings agreeing with one countdown.
    # Two noncontiguous appearances at the same clock are ambiguous.
    runs = defaultdict(list)
    streak = []
    for r in observations:
        if not r:
            streak = []
            continue
        if streak:
            t, p, c = streak[-1]
            dt = r[0] - t
            if p != r[1] or not 0.75 <= dt <= 1.25 or not 0.7 <= c - r[2] <= 1.3:
                streak = []
        if not streak:
            runs[r[1]].append(streak)
        streak.append(r)
    return runs


def locate(runs, period, clock):
    target = seconds(clock)
    candidates = []
    for run in runs.get(period, []):
        if run[0][2] >= target >= run[-1][2]:
            candidates.append(run)
    if len(candidates) != 1:
        return ("ambiguous" if candidates else "unlocated", "")
    run = candidates[0]
    if len(run) < 5 or run[0][2] - target < 3 or target - run[-1][2] < 1:
        return ("short or cut", "")
    nearby = [t + c - target for t, _, c in run if abs(c - target) <= 3]
    if max(nearby) - min(nearby) > 0.6:
        return ("unstable", "")
    return "clock candidate", round(median(nearby), 2)


def scan(path):
    before = path.stat()
    with path.open("rb") as f:
        hasher = hashlib.sha256()
        for block in iter(lambda: f.read(1048576), b""):
            hasher.update(block)
        digest = hasher.hexdigest()
    cache = OUT / (
        "clock-ot-"
        + digest
        + "-"
        + hashlib.sha256(READER.read_bytes()).hexdigest()[:12]
        + ".json"
    )
    if not cache.exists():
        proc = subprocess.run(
            ["/usr/bin/swift", str(READER), str(path)],
            capture_output=True,
            text=True,
            timeout=14400,
            check=True,
        )
        observations = [observation(line) for line in proc.stdout.splitlines()]
        if not observations or path.stat().st_ctime_ns != before.st_ctime_ns:
            raise ValueError("Empty or changed film")
        temp = cache.with_suffix(".tmp")
        temp.write_text(json.dumps(observations))
        temp.replace(cache)
    return match(json.loads(cache.read_text()))


def scopes(studies):
    period = studies & {"PD05", "TS04", "TS05"}
    return " ".join(sorted(studies - period)), " ".join(sorted(period))


def main():
    events = defaultdict(dict)
    for item in read(OUT / "opportunities.csv"):
        g, e = item["game"], item["event"]
        events[g].setdefault(e, [item["period"], item["clock"], set()])[2].add(
            item["study"]
        )
    for item in read(OUT / "film_queue.csv"):
        events[item["game"]].setdefault(
            item["event"], [item["period"], item["clock"], set()]
        )[2].add("000")
    report = []
    for g, items in events.items():
        files = [INBOX / (g + ext) for ext in (".mov", ".mp4", ".m4v")]
        films = [p for p in files if p.is_file() and not p.is_symlink()]
        if len(films) > 1:
            raise ValueError("Multiple film sources for " + g)
        runs = scan(films[0]) if films else {}
        for e, (q, clock, studies) in items.items():
            status, t = locate(runs, q, clock) if films else ("no local film", "")
            event_scope, period_scope = scopes(studies)
            if not event_scope:
                status, t = "continuous period required", ""
            report.append([g, e, q, clock, event_scope, period_scope, status, t])
    path = OUT / "local_cues.csv"
    with path.with_suffix(".tmp").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "game",
                "event",
                "period",
                "clock",
                "event_studies",
                "continuous_period_required",
                "status",
                "video_seconds",
            ]
        )
        w.writerows(report)
    path.with_suffix(".tmp").replace(path)
    print(
        "Local clock candidates",
        sum(row[-2] == "clock candidate" for row in report),
        "of",
        len(report),
    )


if __name__ == "__main__":
    main()
