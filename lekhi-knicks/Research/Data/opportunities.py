"""Private review queues, not tactical labels. Run from the vault with Python 3."""

import csv
import json
import statistics
from collections import Counter, defaultdict
from itertools import groupby
from study000 import LOCAL, SOURCE, read, seconds, verify

BRIDGES, TOWNS, OG, HART, BRUNSON = (
    "3147657",
    "3136195",
    "3934719",
    "3062679",
    "3934672",
)
NY = "18"
IDS = ["PD0" + str(i) for i in range(1, 6)] + ["TS0" + str(i) for i in range(1, 6)]


def shot(row):
    return row["is_field_goal"] == "true"


def bridge_pairs(rows):
    pending = None
    for r in rows:
        if pending:
            reason = ""
            if r["period_number"] != pending["period_number"]:
                reason = "period end"
            elif r["is_substitution"] == "true" and BRIDGES in [
                r["sub_out_player_id"],
                r["sub_in_player_id"],
            ]:
                reason = "substitution"
            elif shot(r) and r["shooter_player_id"] == BRIDGES:
                elapsed = seconds(pending["clock_display_value"]) - seconds(
                    r["clock_display_value"]
                )
                if r["is_end_period_heave"] != "false":
                    reason = "heave or unknown"
                elif (
                    elapsed < 0
                    or r["points_attempted"] not in ("2", "3")
                    or not r["shot_distance"]
                ):
                    reason = "unknown next attempt"
                else:
                    yield pending, r, "paired"
                    pending = None
            if reason:
                yield pending, None, reason
                pending = None
        if (
            shot(r)
            and r["shooter_player_id"] == BRIDGES
            and r["points_attempted"] == "3"
            and r["is_end_period_heave"] == "false"
        ):
            if r["is_made_shot"] not in ("true", "false"):
                yield r, None, "unknown trigger"
            else:
                pending = r
    if pending:
        yield pending, None, "period end"


def candidates(rows):
    # Use over-inclusive film search windows where the action cannot be seen.
    for anchor, nxt, status in bridge_pairs(rows):
        yield "PD01", anchor, status, nxt
    for r in rows:
        if r["team_id"] != NY:
            continue
        if (
            r["is_offensive_rebound"] == "true"
            and r["is_deadball_rebound"] == "false"
            and r["rebound_player_id"]
        ):
            yield "TS01", r, "player offensive board", None
            if r["rebound_player_id"] == TOWNS:
                yield "PD02", r, "Towns offensive board", None
        if shot(r):
            if r["shooter_player_id"] == OG and r["is_driving"] == "true":
                yield "PD03", r, "driving attempt only", None
            if (
                r["is_made_shot"] == "false"
                and r["shooter_player_id"]
                and r["shooter_player_id"] != HART
            ):
                yield "PD04", r, "teammate miss, Hart presence unknown", None
            if r["is_made_shot"] == "false":
                yield "TS03", r, "miss, live rebound and sequence unknown", None
    for _, group in groupby(
        rows, lambda r: (r["period_number"], r["clock_display_value"])
    ):
        changes = [
            r for r in group if r["is_substitution"] == "true" and r["team_id"] == NY
        ]
        if changes:
            yield "TS02", changes[0], "substitution clock", None
    for _, period in groupby(rows, lambda r: r["period_number"]):
        events = list(period)
        for code in ["PD05", "TS04", "TS05"]:
            if code == "PD05" and not any(
                BRUNSON
                in (
                    r["shooter_player_id"],
                    r["assist_player_id"],
                    r["sub_in_player_id"],
                    r["sub_out_player_id"],
                    r["turnover_player_id"],
                )
                for r in events
            ):
                continue
            yield code, events[0], "period for continuous film review", None


def summarize(pairs):
    groups = defaultdict(list)
    games = defaultdict(lambda: defaultdict(list))
    for anchor, nxt, status in pairs:
        side = anchor["is_made_shot"]
        groups[side].append((anchor, nxt, status))
        if nxt:
            games[anchor["game_id"]][side].append(int(nxt["points_attempted"] == "3"))
    result = {}
    for side, items in groups.items():
        observed = [(a, b) for a, b, s in items if b]
        result[side] = dict(
            status=dict(Counter(s for _, _, s in items)),
            next_threes=sum(b["points_attempted"] == "3" for a, b in observed),
            mean_feet=statistics.mean(float(b["shot_distance"]) for a, b in observed)
            if observed
            else None,
            median_seconds=statistics.median(
                seconds(a["clock_display_value"]) - seconds(b["clock_display_value"])
                for a, b in observed
            )
            if observed
            else None,
        )
    differences = [
        statistics.mean(x["false"]) - statistics.mean(x["true"])
        for x in games.values()
        if x["false"] and x["true"]
    ]
    if differences:
        import random

        rng = random.Random(20261223)
        draws = sorted(
            statistics.mean(rng.choices(differences, k=len(differences)))
            for _ in range(10000)
        )
        result["exploratory_game_bootstrap_95"] = [draws[249], draws[9749]]
        result["game_signs"] = dict(
            Counter(
                "lower" if x < 0 else "higher" if x > 0 else "equal"
                for x in differences
            )
        )
    result["overlap_games"] = len(differences)
    result["within_game_difference"] = (
        statistics.mean(differences) if differences else None
    )
    return result


def main():
    verify()
    out = LOCAL / "study000"
    pairs = []
    counts = {code: Counter() for code in IDS}
    with (out / "opportunities.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["study", "game", "period", "clock", "event", "scope", "next_event"]
        )
        for game in read(SOURCE / "index.csv"):
            rows = read(SOURCE / "games" / (game["game_id"] + ".csv"))
            for code, r, status, nxt in candidates(rows):
                counts[code][r["game_id"]] += 1
                writer.writerow(
                    [
                        code,
                        r["game_id"],
                        r["period_number"],
                        r["clock_display_value"],
                        r["id"],
                        status,
                        nxt["id"] if nxt else "",
                    ]
                )
                if code == "PD01":
                    pairs.append((r, nxt, status))
    report = dict(counts=counts, bridges=summarize(pairs))
    # Sensitivity only. Later quarter starts and re-entry are deliberately not bridged.
    for side in ("false", "true"):
        items = [(a, b) for a, b, _ in pairs if a["is_made_shot"] == side and b]
        report["bridges"][side]["median_clock_left"] = statistics.median(
            seconds(a["clock_display_value"]) for a, b in items
        )
        report["bridges"][side]["median_margin_before"] = statistics.median(
            (1 if a["home_team_id"] == NY else -1)
            * (int(a["home_score"]) - int(a["away_score"]))
            - int(a["score_value"] or 0)
            for a, b in items
        )
    (out / "coverage.json").write_text(json.dumps(report, indent=2))
    print({code: (sum(v.values()), len(v)) for code, v in counts.items()})
    print(report["bridges"])


if __name__ == "__main__":
    main()
