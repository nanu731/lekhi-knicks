"""Build contrasting review queues. Only export local candidates on explicit request."""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from statistics import median
from collections import Counter
from itertools import groupby
from pathlib import Path

from comparisons import board, made, yes
from local_film import INBOX, locate, scan
from opportunities import BRUNSON, NY, OG, shot
from study000 import LOCAL, OUT, SOURCE, read, seconds, verify


def candidates(rows):
    for q, group in groupby(rows, lambda r: r["period_number"]):
        period = list(group)
        previous = None
        for j, r in enumerate(period):
            if not shot(r):
                continue
            last = previous
            previous = j
            if r["team_id"] != NY:
                continue
            clock = r["clock_display_value"]
            base = dict(
                event=r["id"],
                period=q,
                clock=clock,
                start="",
                between=0,
                distance=r["shot_distance"],
                player=r["shooter_player_id"],
            )
            result = (
                "made" if made(r) else "blocked" if r["block_player_id"] else "miss"
            )
            dist = float(r["shot_distance"] or -1)
            if base["player"] == OG and 0 <= dist <= 5:
                kind = "drive" if yes(r, "is_driving") else "other"
                yield dict(base, study="PD03", group=kind + " " + result)
            if not made(r):
                b = period[j + 1] if j + 1 < len(period) else None
                opp = board(b) and b["team_id"] not in ("", NY)
                kind = "cut" if yes(r, "is_cutting") else "other"
                yield dict(
                    base,
                    study="TS05",
                    group=kind + (" opponent" if opp else " remaining"),
                )
            if r["is_end_period_heave"] != "false":
                continue
            if (
                base["player"] == BRUNSON
                and 5 <= dist <= 14
                and r["points_attempted"] == "2"
            ):
                kind = "floater" if yes(r, "is_floater") else "other"
                yield dict(
                    base, study="PD07", group=kind + (" made" if made(r) else " miss")
                )
            if last is not None:
                a = period[last]
                if (
                    a["team_id"] not in ("", NY)
                    and made(a)
                    and a["is_end_period_heave"] == "false"
                ):
                    yield dict(
                        base,
                        study="TS06",
                        group=a["points_attempted"] + " to " + r["points_attempted"],
                        start=a["clock_display_value"],
                        between=j - last - 1,
                    )


def pick(rows):
    # One example per contrast per game, favor clean sequences and comparable distances.
    chosen = {}
    for r in rows:
        target = 6 if r["study"] == "PD07" else 2
        rank = (r["between"], abs(float(r["distance"] or -99) - target), r["event"])
        key = (r["study"], r["group"])
        if key not in chosen or rank < chosen[key][0]:
            chosen[key] = rank, r
    return [r for _, r in chosen.values()]


def locked_pairs(pool, saved):
    """Select the exact saved events even when other clocks match better."""
    fields = "event period clock start between study group".split()
    if not saved or len(saved) != len(pool):
        raise ValueError("Shortlist coverage changed")
    chosen = []
    for item, old in zip(pool, saved):
        if old["selected"] not in ("True", "False") or any(
            str(item[k]) != old[k] for k in fields
        ):
            raise ValueError("Shortlist changed")
        if old["selected"] == "True":
            chosen.append(item)
    return chosen


def horn_time(runs, period, target):
    """Provisional only. A last-second target cannot have a full second after it."""
    tails = [r for r in runs.get(period, []) if r[-1][2] < 1]
    if len(tails) != 1 or len(tails[0]) < 7:
        return None
    tail = tails[0][-7:]
    if tail[-1][2] > target or tail[0][2] < target + 5:
        return None
    times = [at + left - target for at, _, left in tail]
    if max(times) - min(times) > 0.6:
        return None
    return median(times)


def window(runs, item):
    q = item["period"]
    status, end = locate(runs, q, item["clock"])
    target = seconds(item["clock"])
    if target < 1:
        end = horn_time(runs, q, target)
        if end is None:
            return None
    elif status != "clock candidate":
        return None
    start = end - 18
    if item["start"]:
        status, t = locate(runs, q, item["start"])
        if status != "clock candidate" or not 0 < end - t <= 38:
            return None
        start = t - 5
    if start >= 0:
        return round(start, 2), round(end + 6, 2)


def export(path, dest, bounds):
    start, end = bounds
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        movie = Path(folder) / "excerpt.mov"
        subprocess.run(
            [
                "/usr/bin/avconvert",
                "--source",
                str(path),
                "--preset",
                "PresetHighestQuality",
                "--start",
                str(start),
                "--duration",
                str(round(end - start, 2)),
                "--output",
                str(movie),
            ],
            check=True,
            timeout=240,
        )
        if movie.stat().st_size == 0:
            raise ValueError("Empty export")
        os.link(movie, dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export", action="store_true", help="Use only authorized local full games."
    )
    parser.add_argument(
        "--include",
        nargs="+",
        default=[],
        help="Additional focal event IDs to retain alongside matched candidates.",
    )
    parser.add_argument(
        "--locked",
        action="store_true",
        help="Use the frozen shortlist.csv without changing the companion queue.",
    )
    parser.add_argument("--stable-sources", type=json.loads, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.locked and args.include:
        parser.error("Cannot add events to a locked shortlist")
    saved = read(OUT / "shortlist.csv") if args.locked else []
    if args.locked and {x["game"] for x in saved} != {
        x["game_id"] for x in read(SOURCE / "index.csv")
    }:
        raise ValueError("Shortlist games changed")
    print("Verified inputs", verify())
    records = []
    for game in read(SOURCE / "index.csv"):
        g = game["game_id"]
        if game["date"] > "2026-12-23" or not g.isdecimal():
            raise ValueError("Outside snapshot")
        pool = list(candidates(read(SOURCE / "games" / (g + ".csv"))))
        sources = [
            p
            for p in INBOX.glob(g + ".*")
            if p.suffix in (".mp4", ".mov", ".m4v")
            and p.is_file()
            and not p.is_symlink()
        ]
        if len(sources) > 1:
            raise ValueError("Choose one source per game")
        runs = None
        if sources and args.export:
            source = sources[0]
            before = source.stat().st_ctime_ns
            if args.stable_sources is not None:
                info = source.stat()
                if args.stable_sources.get(source.name) != [
                    info.st_size,
                    info.st_mtime_ns,
                    before,
                ]:
                    raise ValueError("Intake changed during scan")
            runs = scan(source)
        for r in pool:
            bounds = window(runs, r) if runs is not None else None
            if r["study"] == "TS06" and r["between"]:
                bounds = None
            r.update(
                game=g,
                selected=False,
                clip="",
                status="no film"
                if not sources
                else "not scanned"
                if runs is None
                else "needs manual lookup"
                if not bounds
                else "clock candidate",
            )
            r["bounds"] = bounds
        chosen = (
            locked_pairs(pool, [x for x in saved if x["game"] == g])
            if args.locked
            else pick(pool)
        )
        chosen.extend(x for x in pool if x["event"] in args.include and x not in chosen)
        # A shared play needs a single excerpt with the earliest available lead-in.
        if args.locked:
            for item in chosen:
                if item["bounds"]:
                    item["bounds"] = min(
                        x["bounds"]
                        for x in chosen
                        if x["event"] == item["event"] and x["bounds"]
                    )
        for r in chosen:
            r["selected"] = True
            if not r["bounds"]:
                continue
            directory = LOCAL / "Clips"
            directory.mkdir(exist_ok=True)
            if directory.is_symlink():
                raise ValueError("Invalid output directory")
            token = hashlib.sha256(
                f"{g}-{before}-{r['event']}-{r['bounds']}".encode()
            ).hexdigest()[:20]
            dest = directory / (token + ".mov")
            if dest.is_symlink() or (dest.exists() and not dest.stat().st_size):
                raise ValueError("Invalid output")
            if not dest.exists():
                export(source, dest, r["bounds"])
            if source.stat().st_ctime_ns != before:
                raise ValueError("Source changed. Discard candidate.")
            r.update(clip=dest.name, status="verify identity and visibility")
            if seconds(r["clock"]) < 1:
                r["status"] = "verify horn, identity and visibility"
        records.extend(chosen if args.locked else pool)
    out = OUT / ("shortlist_status.csv" if args.locked else "contrast_queue.csv")
    with tempfile.NamedTemporaryFile(mode="w", dir=OUT, newline="", delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    Path(f.name).replace(out)
    print(Counter((r["study"], r["group"]) for r in records))
    print(
        "Selected",
        sum(r["selected"] for r in records),
        "clips",
        len({r["clip"] for r in records if r["clip"]}),
    )


if __name__ == "__main__":
    main()
