"""Coordinator-only cues for the film checklist. Preserve source order, including stoppages."""

import csv
import random
from collections import Counter, defaultdict
from itertools import groupby
from comparisons import yes, nyshot, made, board
from opportunities import NY, HART, OG, BRUNSON, TOWNS, shot
from rotations import lineups
from second_series import free_pair, steal
from study000 import read, verify, seconds, SOURCE, OUT


def location(r):
    try:
        x, y = (float(r[f"coordinate_{axis}_raw"]) for axis in "xy")
    except (ValueError, TypeError):
        return None
    return (int(x // 10), int(y // 10)) if 0 <= x <= 50 and 0 <= y <= 94 else None


def recovery(r):
    if not r or not yes(r, "is_rebound"):
        return "unresolved"
    if yes(r, "is_deadball_rebound"):
        return "dead flag"
    if not board(r):
        return "team or unclear"
    return (
        "Hart"
        if r["rebound_player_id"] == HART
        else "other Knicks"
        if r["team_id"] == NY
        else "opponent"
    )


def contexts(rows):
    floor, conflicts = lineups(rows)
    for q, part in groupby(rows, lambda r: r["period_number"]):
        seq = list(part)

        def item(code, a, b, flag):
            return [
                code,
                a["game_id"],
                q,
                a["id"],
                b["id"] if b else "",
                flag,
                "quarantine" if conflicts else "provisional",
            ]

        for change, stint in groupby(seq, lambda r: yes(r, "is_substitution")):
            if change:
                continue
            unit = list(stint)
            attempts = [x for x in unit if nyshot(x)]
            flag = "short" if len(attempts) < 2 else "two or more attempts"
            if any(yes(x, "is_timeout") or yes(x, "is_foul") for x in unit):
                flag += " with stoppage"
            yield item("TS02", unit[0], unit[-1], flag)
            if BRUNSON in floor.get(unit[0]["id"], ()):
                yield item("PD05", unit[0], unit[-1], "inferred Brunson stint")
            shuffled = attempts.copy()
            random.Random("TS04-" + unit[0]["id"]).shuffle(shuffled)
            for a, b in zip(attempts, shuffled):
                yield item(
                    "TS04", a, b, "permutation slot within substitution boundaries"
                )
            for label, trip in groupby(unit, lambda r: r["possession_number"]):
                plays = list(trip)
                if (
                    label
                    and any(x["offense_team_id"] == NY for x in plays)
                    and HART in floor.get(plays[0]["id"], ())
                ):
                    yield item(
                        "PD10", plays[0], plays[-1], "provisional same label only"
                    )
        trips = defaultdict(list)
        previous = None
        pools = defaultdict(lambda: [[], []])
        for i, r in enumerate(seq):
            own = r["team_id"] == NY
            b = seq[i + 1] if i + 1 < len(seq) else None
            if (
                own
                and yes(r, "is_free_throw")
                and r["shooter_player_id"] == TOWNS
                and r["ft_kind"] == "regular"
                and r["ft_attempts"] == "2"
            ):
                trips[r["ft_trip_id"]].append((i, r))
            if shot(r) and not made(r):
                if own:
                    yield item("TS03", r, b, recovery(b))
                    if r["shooter_player_id"] != HART:
                        yield item("PD04", r, b, recovery(b))
                    if (
                        board(b)
                        and b["team_id"] == NY
                        and yes(b, "is_offensive_rebound")
                    ):
                        yield item(
                            "TS01",
                            r,
                            b,
                            "raw shot and board bins "
                            + str((location(r), location(b))),
                        )
                elif 0 <= float(r["shot_distance"] or -1) <= 5:
                    yield item("TS07", r, b, recovery(b))
            if shot(r) and made(r):
                if previous is not None and not own:
                    between = seq[previous + 1 : i]
                    label = (
                        "Knicks points"
                        if any(
                            x["team_id"] == NY and int(x["score_value"] or 0) > 0
                            for x in between
                        )
                        else "no Knicks points"
                    )
                    label += (
                        " with Knicks attempt"
                        if any(nyshot(x) for x in between)
                        else " without Knicks attempt"
                    )
                    yield item("TS10", seq[previous], r, label)
                previous = None if own else i
            take = not own and steal(r)
            if take or (own and board(r) and r["is_offensive_rebound"] == "false"):
                left = seconds(r["clock_display_value"])
                if left < 8:
                    continue
                margin = (int(r["home_score"]) - int(r["away_score"])) * (
                    1 if r["home_team_id"] == NY else -1
                )
                band = 0 if abs(margin) <= 5 else 1 if margin > 5 else -1
                pools["TS08", band][0 if take else 1].append((left, i))
                if take and OG in floor.get(r["id"], ()) and location(r) is not None:
                    pools["PD09", location(r)][
                        0 if r["steal_player_id"] == OG else 1
                    ].append((left, i))
        for trip, pair in trips.items():
            result = free_pair(pair) if trip else None
            yield item(
                "PD06",
                pair[0][1],
                pair[-1][1],
                "check"
                if result is None
                else "validated adjacent"
                if result[2]
                else "validated interrupted",
            )
        for (code, key), (targets, controls) in pools.items():
            for left, i in targets:
                match = min(
                    controls, key=lambda x: (abs(x[0] - left), x[1]), default=None
                )
                if match is None or abs(match[0] - left) > 120:
                    yield item(code, seq[i], None, "unmatched within two minutes")
                else:
                    controls.remove(match)
                    yield item(
                        code,
                        seq[i],
                        seq[match[1]],
                        "provisional same quarter " + str(key),
                    )


def main():
    verify()
    result = []
    for game in read(SOURCE / "index.csv"):
        if game["date"] > "2026-12-23":
            raise ValueError("Holdout")
        result.extend(contexts(read(SOURCE / "games" / (game["game_id"] + ".csv"))))
    dest = OUT / "film_context.csv"
    with dest.with_suffix(".tmp").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow("study game period event related flag rotation".split())
        w.writerows(result)
    dest.with_suffix(".tmp").replace(dest)
    print(Counter(r[0] for r in result))


if __name__ == "__main__":
    main()
