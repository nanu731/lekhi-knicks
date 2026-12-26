"""Exploratory lineup checks. Never change source events or certify tactical opportunities."""

import csv
import json
from collections import Counter, defaultdict
from opportunities import HART, NY, shot
from study000 import LOCAL, SOURCE, boundary_checks, name, read, seconds, verify


def ledger(rows, book):
    """Use official period starters and source-ordered events, independent of possession labels."""
    time_on = Counter()
    differential = Counter()
    clock_differential = Counter()
    running = [0, 0]
    errors = []
    for q, starters in enumerate(book["starters"], 1):
        floor = {key for side in starters for key in side}
        key_for = {name(v[1]): k for k, v in book["players"].items()}
        previous = 720
        previous_clock = None
        for r in rows:
            if int(r["period_number"]) != q:
                continue
            clock = seconds(r["clock_display_value"])
            if clock != previous_clock:
                first_unit = floor.copy()
                previous_clock = clock
            if r["is_substitution"] == "true" and clock < 720:
                for k in floor:
                    time_on[k] += previous - clock
                previous = clock
                floor.remove(key_for[r["sub_out_player_name"]])
                floor.add(key_for[r["sub_in_player_name"]])
            for team in ("NY", book["players"][starters[0][0]][0]):
                if sum(book["players"][k][0] == team for k in floor) != 5:
                    errors.append(r["id"])
            pts = int(r["score_value"] or 0)
            if pts:
                away = r["team_id"] == r["away_team_id"]
                running[0 if away else 1] += pts
                for k in first_unit:
                    clock_differential[k] += (
                        pts if (book["players"][k][0] == "NY") == away else -pts
                    )
                for k in floor:
                    differential[k] += (
                        pts if (book["players"][k][0] == "NY") == away else -pts
                    )
            if running != [int(r["away_score"]), int(r["home_score"])]:
                errors.append(r["id"])
        for k in floor:
            time_on[k] += previous
    return dict(
        score_or_unit_errors=errors,
        max_seconds_error=round(
            max(abs(time_on[k] - seconds(v[2])) for k, v in book["players"].items()), 2
        ),
        clock_start_errors={
            k: [v[-2], clock_differential[k]]
            for k, v in book["players"].items()
            if v[-2] != clock_differential[k]
        },
        plus_minus_errors={
            k: [v[-2], differential[k]]
            for k, v in book["players"].items()
            if v[-2] != differential[k]
        },
    )


def control_changes(rows):
    """Check each label boundary against the preceding live action. Leave ambiguous cases open."""
    counts = Counter()
    unresolved = []
    last = previous = None
    for r in rows:
        if not r["possession_number"]:
            continue
        if previous and r["possession_number"] != previous["possession_number"]:
            new = r["offense_team_id"]
            if previous["period_number"] != r["period_number"]:
                reason = "period change"
            elif (
                r["type_text"] == "Defensive Rebound"
                and r["rebound_player_id"]
                and new == r["team_id"]
                and last
                and last["team_id"] != new
                and (last["is_field_goal"] == "true" or last["is_free_throw"] == "true")
                and last["score_value"] == "0"
            ):
                reason = "player defensive board"
            elif (
                last
                and last["team_id"]
                and new
                and new != last["team_id"]
                and last["is_turnover"] == "true"
            ):
                reason = "turnover"
            elif (
                last
                and last["team_id"]
                and new
                and new != last["team_id"]
                and last["is_made_shot"] == "true"
                and last["is_field_goal"] == "true"
            ):
                reason = "made field goal"
            elif (
                last
                and last["is_free_throw"] == "true"
                and last["score_value"] == "1"
                and last["ft_kind"] == "regular"
                and last["ft_number"] == last["ft_attempts"]
                and new
                and new != last["team_id"]
            ):
                reason = "made final free throw"
            else:
                reason = "review"
                unresolved.append([previous["id"], r["id"]])
            counts[reason] += 1
        if any(
            r[key] == "true"
            for key in (
                "is_field_goal",
                "is_free_throw",
                "is_turnover",
                "is_rebound",
                "is_jump_ball",
            )
        ):
            last = r
        previous = r
    return dict(screens=counts, unresolved=unresolved)


def lineups(rows):
    # A first substitution out suggests a starter. Missing substitutions can invalidate this.
    floor = defaultdict(set)
    seen = set()
    flags = []
    for r in rows:
        if r["is_substitution"] == "true":
            out = r["sub_out_player_id"]
            if out not in seen:
                floor[r["team_id"]].add(out)
            seen.update([out, r["sub_in_player_id"]])
    if len(floor) != 2 or any(len(five) != 5 or "" in five for five in floor.values()):
        return {}, ["incomplete opening unit"]
    states = {}
    for r in rows:
        team = r["team_id"]
        if r["is_substitution"] == "true":
            inc, out = r["sub_in_player_id"], r["sub_out_player_id"]
            if (
                team not in floor
                or not inc
                or inc in floor[team]
                or out not in floor[team]
            ):
                flags.append(r["id"])
                continue
            floor[team].remove(out)
            floor[team].add(inc)
        if shot(r) and r["shooter_player_id"] not in floor.get(team, set()):
            flags.append(r["id"])
        states[r["id"]] = frozenset(floor[NY])
    return ({} if flags else states), flags


def screen(rows):
    states, flags = lineups(rows)
    counts = Counter()
    decisions = []
    fields = [key for key in rows[0] if key.endswith("player_id")] if rows else []
    recorded = any(r[key] == HART for r in rows for key in fields)
    for r in rows:
        if r["team_id"] != NY:
            continue
        if (
            shot(r)
            and r["is_made_shot"] == "false"
            and r["shooter_player_id"]
            and r["shooter_player_id"] != HART
        ):
            tag = (
                "uncertain rotation"
                if not states
                else "no recorded participation"
                if not recorded
                else "on"
                if HART in states[r["id"]]
                else "off"
            )
            counts[tag] += 1
            decisions.append([r["game_id"], r["id"], tag])
    checks = boundary_checks(rows)
    return dict(
        rotation_conflicts=flags,
        hart=counts,
        split_pairs=checks["split_foul_turnover"],
        missing_pairs=checks["missing_foul_turnover"],
        unmatched_turnovers=checks["unmatched_foul_turnover"],
        boundaries=control_changes(rows),
    ), decisions


def main():
    verify()
    out = LOCAL / "study000"
    books = json.loads((out / "books.json").read_text())
    report = {}
    with (out / "hart_screen.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["game", "event", "hart_status"])
        for game in read(SOURCE / "index.csv"):
            g = game["game_id"]
            rows = read(SOURCE / "games" / (g + ".csv"))
            report[g], decisions = screen(rows)
            writer.writerows(decisions)
            if g in books:
                check = ledger(rows, books[g])
                report[g]["pilot"] = check
                print(
                    g,
                    check["max_seconds_error"],
                    len(check["plus_minus_errors"]),
                    len(check["clock_start_errors"]),
                    len(check["score_or_unit_errors"]),
                )
    (out / "rotations.json").write_text(json.dumps(report, indent=2))
    for g, v in report.items():
        if v["rotation_conflicts"]:
            print("unresolved", g, v["rotation_conflicts"][:5])
    print("Hart", sum((v["hart"] for v in report.values()), Counter()))
    for key in ("split_pairs", "missing_pairs", "unmatched_turnovers"):
        print(key, sum(len(v[key]) for v in report.values()))
    print(
        "boundary screens",
        sum((v["boundaries"]["screens"] for v in report.values()), Counter()),
    )


if __name__ == "__main__":
    main()
