"""Registered descriptive comparisons. Keep counts by game for independent checks."""

import json
from collections import Counter, defaultdict
from itertools import groupby
from study000 import SOURCE, OUT, seconds, read, verify
from opportunities import NY, OG, HART, TOWNS, BRUNSON, shot, bridge_pairs
from rotations import screen


def yes(r, k):
    return r[k] == "true"


def made(r):
    return yes(r, "is_made_shot")


def nyshot(r):
    return shot(r) and r["team_id"] == NY


def board(r):
    return bool(
        r
        and yes(r, "is_rebound")
        and r["rebound_player_id"]
        and r["is_deadball_rebound"] == "false"
    )


def elapsed(a, b):
    return seconds(a["clock_display_value"]) - seconds(b["clock_display_value"])


def after_board(rows, i):
    # Only uninterrupted sequences count. Running out of period time censors.
    start = rows[i]
    for r in rows[i + 1 :]:
        dt = elapsed(start, r)
        if dt < 0:
            return "uncertain"
        if dt > 7:
            return "no early shot"
        if shot(r):
            return "early shot" if r["team_id"] and r["team_id"] != NY else "uncertain"
        if any(
            yes(r, k)
            for k in (
                "is_turnover",
                "is_rebound",
                "is_foul",
                "is_timeout",
                "is_substitution",
                "is_jump_ball",
                "is_free_throw",
            )
        ):
            return "interrupted"
        if any(
            word in r["type_text"].casefold()
            for word in (
                "violation",
                "replay",
                "review",
                "challenge",
                "kicked ball",
                "delay of game",
                "delay technical",
            )
        ):
            return "interrupted"
    return (
        "no early shot"
        if seconds(start["clock_display_value"]) >= 7
        else "short period"
    )


def repeat_counts(rows, counts, prefix=""):
    shooters = [r["shooter_player_id"] for r in rows if nyshot(r)]
    if len(shooters) > 1 and all(shooters):
        counts[prefix + "repeat"] += sum(x == y for x, y in zip(shooters, shooters[1:]))
        counts[prefix + "adjacent"] += len(shooters) - 1
        counts[prefix + "expected"] += sum(
            n * (n - 1) for n in Counter(shooters).values()
        ) / len(shooters)


def analyze(rows):
    out = defaultdict(Counter)
    checks, exposure = screen(rows)
    hart = {e: h for _, e, h in exposure}
    for a, b, _ in bridge_pairs(rows):
        if b:
            out["PD01"][
                "after "
                + ("make" if made(a) else "miss")
                + " next "
                + b["points_attempted"]
            ] += 1
    for _, group in groupby(rows, lambda r: r["period_number"]):
        period = list(group)
        repeat_counts(period, out["TS04"])
        for change, stint in groupby(period, lambda r: yes(r, "is_substitution")):
            if not change:
                repeat_counts(stint, out["TS04"], "stint ")
        misses = Counter()
        last_change = None
        for i, a in enumerate(period):
            b = period[i + 1] if i + 1 < len(period) else None
            if nyshot(a) and a["assist_player_id"] == BRUNSON:
                out["PD05"]["assists"] += 1
            if yes(a, "is_turnover") and a["turnover_player_id"] == BRUNSON:
                out["PD05"]["turnovers"] += 1
            if (
                yes(a, "is_substitution")
                and a["team_id"] == NY
                and a["clock_display_value"] != last_change
            ):
                last_change = a["clock_display_value"]
                attempts = []
                for r in period[i + 1 :]:
                    if (
                        yes(r, "is_substitution")
                        and r["clock_display_value"] != last_change
                    ):
                        break
                    if nyshot(r):
                        attempts.append(r)
                    if len(attempts) == 2:
                        break
                if len(attempts) == 2:
                    out["TS02"]["paired"] += 1
                    out["TS02"]["first made"] += made(attempts[0])
                    out["TS02"]["second made"] += made(attempts[1])
                else:
                    out["TS02"]["unpaired"] += 1
            if board(a) and a["team_id"] == NY and yes(a, "is_offensive_rebound"):
                tag = "other"
                if b and nyshot(b) and b["shooter_player_id"]:
                    same = b["shooter_player_id"] == a["rebound_player_id"]
                    tag = (
                        ("same fast" if 0 <= elapsed(a, b) <= 2 else "same later")
                        if same
                        else "teammate"
                    )
                    tag += " made" if made(b) else " missed"
                out["TS01"][tag] += 1
                if a["rebound_player_id"] == TOWNS:
                    out["PD02"][tag] += 1
            if not nyshot(a):
                continue
            if (
                a["shooter_player_id"] == OG
                and a["shot_distance"]
                and 0 <= float(a["shot_distance"]) <= 5
            ):
                out["PD03"][
                    ("drive" if yes(a, "is_driving") else "other")
                    + (" blocked" if a["block_player_id"] else " unblocked")
                ] += 1
            if made(a):
                continue
            if a["id"] in hart:
                out["PD04"][
                    hart[a["id"]]
                    + (
                        " Hart"
                        if board(b) and b["rebound_player_id"] == HART
                        else " teammate"
                        if board(b) and b["team_id"] == NY
                        else " other"
                    )
                ] += 1
            opp = board(b) and b["team_id"] and b["team_id"] != NY
            out["TS05"][
                ("cut" if yes(a, "is_cutting") else "other")
                + (" opponent" if opp else " remaining")
            ] += 1
            p = a["possession_number"]
            misses[p] += 1
            if not opp:
                continue
            if p and misses[p] == 1:
                kind = "first"
            elif (
                p
                and misses[p] == 2
                and i >= 2
                and board(period[i - 1])
                and yes(period[i - 1], "is_offensive_rebound")
                and period[i - 1]["team_id"] == NY
                and nyshot(period[i - 2])
                and not made(period[i - 2])
                and period[i - 1]["possession_number"]
                == period[i - 2]["possession_number"]
                == p
            ):
                kind = "second"
            else:
                out["TS03"]["excluded"] += 1
                continue
            out["TS03"][kind + " " + after_board(period, i + 1)] += 1
    return bool(checks["rotation_conflicts"]), out


def main():
    verify()
    games = {}
    totals = {k: defaultdict(Counter) for k in ("all", "rotation_screened")}
    for entry in read(SOURCE / "index.csv"):
        g = entry["game_id"]
        conflict, results = analyze(read(SOURCE / "games" / (g + ".csv")))
        games[g] = dict(conflict=conflict, counts=results)
        for k, group in totals.items():
            if conflict and k != "all":
                continue
            for study, counts in results.items():
                group[study].update(counts)
    (OUT / "comparisons.json").write_text(
        json.dumps(dict(groups=totals, games=games), indent=2, sort_keys=True)
    )
    print("Exploratory comparisons", len(games), "games", len(totals["all"]), "studies")


if __name__ == "__main__":
    main()
