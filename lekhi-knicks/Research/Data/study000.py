"""Replay the two-game feasibility audit. All derived records stay in Local."""

import csv
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

LOCAL = Path(__file__).resolve().parent / "Local"
SOURCE = LOCAL / "2026-12-23"
OUT = LOCAL / "study000"
FIELDS = "FG FGA 3P 3PA FT FTA OR DR TOT A PF ST TO BS PTS".split()


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def seconds(clock):
    minutes, secs = clock.split(":")
    return 60 * int(minutes or 0) + float(secs)


def name(value):
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()


def verify():
    manifest = json.loads((SOURCE / "manifest.json").read_text())
    for file, expected in manifest["sha256"].items():
        digest = hashlib.sha256()
        with (SOURCE / file).open("rb") as f:
            for block in iter(lambda: f.read(1048576), b""):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError(f"Source changed: {file}")
    return len(manifest["sha256"])


def tally(rows):
    stats = defaultdict(Counter)
    for r in rows:
        player = r["shooter_player_name"]
        if r["is_field_goal"] == "true":
            made = int(r["is_made_shot"] == "true")
            pts = int(r["points_attempted"])
            stats[player].update(FG=made, FGA=1, PTS=pts * made)
            if pts == 3:
                stats[player].update({"3P": made, "3PA": 1})
        if r["is_free_throw"] == "true":
            made = int(r["score_value"] or 0)
            stats[player].update(FT=made, FTA=1, PTS=made)
        for key, field in [
            ("assist", "A"),
            ("steal", "ST"),
            ("block", "BS"),
            ("turnover", "TO"),
            ("foul", "PF"),
            ("rebound", "TOT"),
        ]:
            actor = r[key + "_player_name"]
            if not actor:
                continue
            if key == "foul" and r["is_technical"] == "true":
                continue
            stats[actor][field] += 1
            if key == "rebound":
                stats[actor]["OR" if r["is_offensive_rebound"] == "true" else "DR"] += 1
    return stats


def rotation(rows, book):
    names = {k: name(v[1]) for k, v in book["players"].items()}
    pairs = Counter()
    logged = Counter()
    official = Counter()
    provider = Counter()
    for q, clock, incoming, outgoing in book["subs"]:
        pairs[q, seconds(clock), names[incoming], names[outgoing]] += 1
        for direction, who in [("in", incoming), ("out", outgoing)]:
            official[q, seconds(clock), direction, names[who]] += 1
    conflicts = []
    floor = set()
    for q, starters in enumerate(book["starters"], 1):
        initial = {names[k] for side in starters for k in side}
        if len(initial) != 10:
            raise ValueError("Incomplete starters")
        period = [r for r in rows if int(r["period_number"]) == q]
        if q == 1:
            floor = initial.copy()
        opened = False
        for r in period:
            time = seconds(r["clock_display_value"])
            if not opened and time < 720:
                if floor != initial:
                    conflicts.append([q, "starters", sorted(floor ^ initial)])
                floor = initial.copy()
                opened = True
            if r["is_substitution"] == "true":
                inc, out = r["sub_in_player_name"], r["sub_out_player_name"]
                if time != 720:
                    logged[q, time, inc, out] += 1
                    provider[q, time, "in", inc] += 1
                    provider[q, time, "out", out] += 1
                if out not in floor or inc in floor:
                    conflicts.append([q, r["id"], inc, out])
                floor.discard(out)
                floor.add(inc)
            if r["is_field_goal"] == "true" and r["shooter_player_name"] not in floor:
                conflicts.append([q, r["id"], "shooter off floor"])
    return dict(
        pair_disagreements=sum((pairs - logged).values()),
        book_changes=len(book["subs"]),
        provider_changes=sum(provider.values()) // 2,
        missing=list((official - provider).elements()),
        extra=list((provider - official).elements()),
        lineup_flags=conflicts,
    )


def boundary_checks(rows):
    # Provider-specific consistency screens, never a possession reconstruction.
    flags = defaultdict(list)
    fouls = {}
    previous = None
    anchor = None
    for r in rows:
        if r["is_field_goal"] == "true":
            if r["offense_team_id"] != r["team_id"]:
                flags["shot_team_conflict"].append(r["id"])
            if anchor and anchor["period_number"] == r["period_number"]:
                same_team = anchor["team_id"] == r["team_id"]
                same_label = anchor["possession_number"] == r["possession_number"]
                if same_team != same_label:
                    flags["shot_after_control_event"].append(r["id"])
            anchor = None
        if (
            r["is_rebound"] == "true"
            and r["is_team_play"] != "true"
            and r["is_deadball_rebound"] == "false"
        ):
            anchor = r
        elif any(
            r[k] == "true"
            for k in ["is_turnover", "is_jump_ball", "is_free_throw", "is_foul"]
        ):
            anchor = None
        # A replay challenge may separate the foul from its turnover entry.
        stamp = (r["period_number"], r["clock_display_value"], r["team_id"])
        if r["is_foul"] == "true" and r["foul_player_id"]:
            fouls[stamp, r["foul_player_id"]] = r
        if r["type_text"] == "Offensive Foul Turnover":
            foul = fouls.pop((stamp, r["turnover_player_id"]), None)
            if foul is None:
                flags["unmatched_foul_turnover"].append(r["id"])
            elif not (foul["possession_number"] and r["possession_number"]):
                flags["missing_foul_turnover"].append([foul["id"], r["id"]])
            elif foul["possession_number"] != r["possession_number"]:
                flags["split_foul_turnover"].append([foul["id"], r["id"]])
        if not r["possession_number"]:
            flags["unlabelled"].append(r["id"])
            continue
        if previous and previous["period_number"] == r["period_number"]:
            switch = r["possession_number"] != previous["possession_number"]
            if (
                r["is_rebound"] == "true"
                and r["is_offensive_rebound"] == "true"
                and switch
            ):
                flags["switch_at_offensive_board"].append(r["id"])
            if (
                not switch
                and r["offense_team_id"]
                and previous["offense_team_id"]
                and r["offense_team_id"] != previous["offense_team_id"]
            ):
                flags["offense_changed_within_label"].append(r["id"])
        previous = r
    return flags


def audit(game, book):
    rows = read(SOURCE / "games" / (game + ".csv"))
    totals = tally(rows)
    expected = {
        name(v[1]): dict(zip(FIELDS, v[3:-2] + v[-1:]))
        for v in book["players"].values()
    }
    differences = {}
    for p in sorted(expected.keys() | totals.keys()):
        delta = {
            f: [expected.get(p, {}).get(f), totals[p][f]]
            for f in FIELDS
            if expected.get(p, {}).get(f) != totals[p][f]
        }
        if delta:
            differences[p] = delta
    scores = []
    for side in ["away", "home"]:
        cumulative = [
            int([r for r in rows if int(r["period_number"]) == q][-1][side + "_score"])
            for q in range(1, 5)
        ]
        scores.append(
            [b - a for a, b in zip([0] + cumulative, cumulative)] + cumulative[-1:]
        )
    unresolved = [
        r["id"]
        for r in rows
        if r["is_free_throw"] == "true" and r["offense_team_id"] != r["team_id"]
    ]
    return dict(
        ft_offense_review=unresolved,
        players=len(expected),
        differences=differences,
        scores=scores,
        book_scores=book["scores"],
        rotation=rotation(rows, book),
        flags=boundary_checks(rows),
    )


def review_sample(books):
    # Round robin across periods. No outcome or shot descriptor in reviewer file.
    sample = []
    counts = {}
    for game in books:
        rows = read(SOURCE / "games" / (game + ".csv"))
        attempts = [
            r
            for r in rows
            if r["shooter_player_id"] == "3147657"
            and r["is_field_goal"] == "true"
            and r["is_end_period_heave"] == "false"
        ]
        counts[game] = len(attempts)
        buckets = [
            [r for r in attempts if int(r["period_number"]) == q] for q in range(1, 5)
        ]
        for bucket in buckets:
            bucket.sort(key=lambda r: hashlib.sha256(r["id"].encode()).digest())
        chosen = []
        while len(chosen) < 10 and any(buckets):
            for bucket in buckets:
                if bucket and len(chosen) < 10:
                    chosen.append(bucket.pop())
        for r in chosen:
            sample.append(
                [
                    game,
                    r["period_number"],
                    r["clock_display_value"],
                    r["id"],
                    r["v3_game_id"],
                    r["v3_action_number"],
                ]
            )
    with (OUT / "film_queue.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["game", "period", "clock", "event", "candidate_game", "candidate_action"]
        )
        writer.writerows(sample)
    print(
        "Bridges field goals excluding flagged heaves",
        counts,
        "review slots",
        len(sample),
    )


if __name__ == "__main__":
    print("Source files verified", verify())
    books = json.loads((OUT / "books.json").read_text())
    review_sample(books)
    report = {game: audit(game, books[game]) for game in ("401910071", "401910160")}
    (OUT / "audit.json").write_text(json.dumps(report, indent=2))
    for game, result in report.items():
        print(
            game,
            result["players"],
            result["scores"] == result["book_scores"],
            result["differences"],
        )
        print(result["rotation"], "FT offense review", len(result["ft_offense_review"]))
        print({k: len(v) for k, v in result["flags"].items()})
