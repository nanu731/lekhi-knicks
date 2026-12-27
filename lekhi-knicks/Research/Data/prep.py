"""Private search windows only. Never infer visibility or possession from a candidate."""

import csv
import json
from collections import Counter
from itertools import groupby
from study000 import SOURCE, OUT, seconds, read, verify
from opportunities import NY, BRIDGES, BRUNSON, TOWNS, HART, OG, shot, candidates
from comparisons import board, made, yes
from rotations import screen, ledger


def collect(rows):
    _, exposure = screen(rows)
    hart = {i: a for _, i, a in exposure}
    for code, r, scope, b in candidates(rows):
        if code == "PD05":
            continue
        if code == "PD04":
            scope = hart.get(r["id"], "unknown")
        yield code, r, scope, b
    for _, group in groupby(rows, lambda x: x["period_number"]):
        part = list(group)
        for code in ("PD03", "PD05", "PD08", "PD10", "TS06"):
            yield code, part[0], "continuous period including no attempt", part[-1]
        if int(part[0]["period_number"]) <= 3:
            close = next(
                (r for r in part if seconds(r["clock_display_value"]) <= 45), None
            )
            if close:
                yield "TS09", close, "final 45 seconds plus lead-in", part[-1]
        last = None
        gap = None
        run = 0
        for i, r in enumerate(part):
            own = r["team_id"] == NY
            if yes(r, "is_substitution"):
                gap = None
            if (
                not own
                and yes(r, "is_turnover")
                and yes(r, "is_steal")
                and yes(r, "is_live_ball_turnover")
                and r["steal_player_id"]
            ):
                yield (
                    "PD09",
                    r,
                    "Anunoby steal" if r["steal_player_id"] == OG else "other steal",
                    None,
                )
                yield "TS08", r, "steal", None
            if own and board(r) and r["is_offensive_rebound"] == "false":
                yield "TS08", r, "player board", None
            if (
                own
                and r["shooter_player_id"] == TOWNS
                and r["ft_kind"] == "regular"
                and r["ft_number"] == "1"
                and r["ft_attempts"] == "2"
                and yes(r, "is_free_throw")
            ):
                b = next(
                    (
                        x
                        for x in part[i + 1 :]
                        if x["ft_trip_id"] == r["ft_trip_id"]
                        and x["ft_number"] == "2"
                        and x["shooter_player_id"] == TOWNS
                    ),
                    None,
                )
                yield "PD06", r, "regular pair" if b else "check trip", b
            if not shot(r):
                continue
            dist = float(r["shot_distance"] or -1)
            if (
                own
                and r["shooter_player_id"] == BRUNSON
                and 5 <= dist <= 14
                and r["points_attempted"] == "2"
            ):
                yield (
                    "PD07",
                    r,
                    "floater" if yes(r, "is_floater") else "other two",
                    None,
                )
            if own and r["is_end_period_heave"] == "false":
                if r["shooter_player_id"] == BRIDGES:
                    if gap and gap[1]:
                        yield "PD08", gap[0], str(gap[1]) + " intervening shots", r
                    gap = [r, 0]
                elif gap:
                    gap[1] += 1
            if own and r["assist_player_id"] == HART:
                yield "PD10", r, "check same trip and next exchange", None
            if not own and not made(r) and 0 <= dist <= 5:
                yield "TS07", r, "block" if r["block_player_id"] else "other miss", None
            if made(r):
                run = 0 if own else run + 1
                if run >= 2:
                    yield "TS10", r, "score sequence, verify intervening attempts", None
            if (
                last
                and not last["team_id"] == NY
                and made(last)
                and last["is_end_period_heave"] == "false"
            ):
                yield "TS06", last, "reply" if own else "no immediate Knicks attempt", r
            last = r
        if last and last["team_id"] != NY and made(last):
            yield "TS06", last, "period ended", None


def build():
    verify()
    result = []
    flags = []
    blind = []
    books = json.loads((OUT / "books.json").read_text())
    for game in read(SOURCE / "index.csv"):
        if game["date"] > "2026-12-23":
            raise ValueError("Holdout")
        g = game["game_id"]
        rows = read(SOURCE / "games" / (g + ".csv"))
        audit, _ = screen(rows)

        def flag(kind, a, b=""):
            flags.append([g, kind, a, b])

        for k in ("split_pairs", "missing_pairs"):
            for a, b in audit[k]:
                flag(k, a, b)
        for a, b in audit["boundaries"]["unresolved"]:
            flag("boundary", a, b)
        for e in audit["rotation_conflicts"]:
            flag("rotation", e)
        if g in books:
            stats = ledger(rows, books[g])
            if stats["score_or_unit_errors"] or stats["clock_start_errors"]:
                raise ValueError(g)
            for r in rows:
                if not r["possession_number"]:
                    flag("pilot missing possession", r["id"])
        for r in rows:
            if r["team_id"] == NY and (
                yes(r, "is_turnover") or yes(r, "is_free_throw")
            ):
                blind.append(
                    [
                        g,
                        r["period_number"],
                        r["clock_display_value"],
                        r["id"],
                        "check for shotless possession",
                    ]
                )
        for q, part in groupby(rows, lambda x: x["period_number"]):
            first = next(part)
            blind.append(
                [
                    g,
                    q,
                    first["clock_display_value"],
                    first["id"],
                    "scan entire period for unseen passes, cuts and empty trips",
                ]
            )
        for code, r, scope, end in collect(rows):
            result.append(
                [
                    code,
                    g,
                    r["period_number"],
                    r["clock_display_value"],
                    r["id"],
                    end["id"] if end else "",
                    scope,
                    "quarantine" if audit["rotation_conflicts"] else "provisional",
                ]
            )
    counts = Counter(x[0] for x in result)
    if set(counts) != {f"{s}{i:02}" for s in ("PD", "TS") for i in range(1, 11)}:
        raise ValueError("Coverage")
    for name, keys, body in [
        (
            "search_windows",
            "study game period clock event through scope rotation",
            result,
        ),
        ("exceptions", "game flag event related", flags),
        ("no_shot_search", "game period clock event instruction", blind),
    ]:
        path = OUT / (name + ".csv")
        with path.with_suffix(".tmp").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(keys.split())
            w.writerows(body)
        path.with_suffix(".tmp").replace(path)
    print(dict(sorted(counts.items())), Counter(r[1] for r in flags), len(blind))


if __name__ == "__main__":
    build()
