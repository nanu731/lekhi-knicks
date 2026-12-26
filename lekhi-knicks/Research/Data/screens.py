"""Exploratory source-order counts. No film labels or possession assumptions."""

import csv
import json
from collections import Counter, defaultdict
from itertools import groupby
from study000 import SOURCE, OUT, read, verify, seconds
from opportunities import candidates, shot, NY, BRUNSON
from rotations import screen

VIDEOS = {"401910071": "X8zDVlSpFbE", "401910160": "pvXN4D21Nb8"}


def follow(rows, i):
    if i + 1 < len(rows) and rows[i + 1]["period_number"] == rows[i]["period_number"]:
        return rows[i + 1]
    return None


def main():
    verify()
    totals = defaultdict(Counter)
    windows = []
    for game in read(SOURCE / "index.csv"):
        g = game["game_id"]
        rows = read(SOURCE / "games" / (g + ".csv"))
        checks, hart = screen(rows)
        exposure = {e: h for _, e, h in hart}
        index = {r["id"]: i for i, r in enumerate(rows)}
        periods = {q: list(rs) for q, rs in groupby(rows, lambda r: r["period_number"])}
        for code, a, status, nxt in candidates(rows):
            e = a["id"]
            q = a["period_number"]
            i = index[e]
            b = follow(rows, i)
            own = b and shot(b) and b["team_id"] == NY
            shots = [r for r in periods[q] if shot(r) and r["team_id"] == NY]
            if code == "PD01":
                tag = status if not nxt else "next " + nxt["points_attempted"]
            elif code in ("PD02", "TS01"):
                if own:
                    wait = seconds(a["clock_display_value"]) - seconds(
                        b["clock_display_value"]
                    )
                    same = b["shooter_player_id"] == a["rebound_player_id"]
                    tag = (
                        ("same within 2s" if wait <= 2 else "same later")
                        if same
                        else "teammate"
                    )
                else:
                    tag = "other or stop"
            elif code == "PD03":
                tag = (
                    "blocked"
                    if a["block_player_id"]
                    else "made"
                    if a["is_made_shot"] == "true"
                    else "other miss"
                )
            elif code == "PD04":
                tag = exposure[e]
            elif code == "PD05":
                tag = (
                    "assist recorded"
                    if any(r["assist_player_id"] == BRUNSON for r in shots)
                    else "no recorded assist"
                )
            elif code == "TS02":
                change = next(
                    (
                        r
                        for r in rows[i + 1 :]
                        if r["period_number"] == q
                        and (
                            shot(r)
                            or (
                                r["is_substitution"] == "true"
                                and r["clock_display_value"] != a["clock_display_value"]
                            )
                        )
                    ),
                    None,
                )
                tag = (
                    "rotation unresolved"
                    if checks["rotation_conflicts"]
                    else "no shot before next change"
                    if not change or not shot(change)
                    else "NY first shot"
                    if change["team_id"] == NY
                    else "opponent first shot"
                )
            elif code == "TS03":
                tag = (
                    ("NY board" if b["team_id"] == NY else "opponent board")
                    if b
                    and b["is_rebound"] == "true"
                    and b["rebound_player_id"]
                    and b["is_deadball_rebound"] == "false"
                    else "other or stop"
                )
            elif code == "TS04":
                tag = (
                    "adjacent shooter repeat"
                    if any(
                        x["shooter_player_id"]
                        and x["shooter_player_id"] == y["shooter_player_id"]
                        for x, y in zip(shots, shots[1:])
                    )
                    else "no adjacent repeat"
                )
            else:
                tag = (
                    "cut shot tagged"
                    if any(r["is_cutting"] == "true" for r in shots)
                    else "no cut shot tagged"
                )
            totals[code][tag] += 1
            windows.append([g, q, a["clock_display_value"], e, code, tag])
    print(json.dumps(totals, sort_keys=True))
    with (OUT / "screens.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["game", "period", "clock", "event", "study", "screen"])
        writer.writerows(windows)


if __name__ == "__main__":
    main()
