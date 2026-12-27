"""Replay the ten exploratory screens against the same frozen league schedule.

Run with /opt/anaconda3/bin/python3 -B Research/Data/league_review.py.
All observations and resulting estimates stay in the ignored Local directory.
"""

import csv
import json
from collections import Counter, defaultdict
from itertools import groupby

import numpy as np

from comparisons import board, elapsed, made, yes
from opportunities import NY, BRIDGES, TOWNS, OG, HART, BRUNSON, shot
from study000 import SOURCE, LOCAL, OUT, seconds, verify, read

TARGETS = dict(
    PD01=BRIDGES,
    PD02=TOWNS,
    PD03=OG,
    PD04=HART,
    PD05=BRUNSON,
    TS01="",
    TS02="",
    TS03="",
    TS04="",
    TS05="",
)
LIMITS = {
    "PD01": (7, 0),
    "PD02": (8, 18),
    "PD03": (23, 28),
    "PD04": (298, 210),
    "PD05": (115, 0),
}
REPORT = LOCAL / "Reports" / "league.json"
DRAWS = 20000


def season():
    seen = set()
    with (SOURCE / "season.csv").open(newline="") as f:
        rr = csv.reader(f)
        header = next(rr)
        fields = set(
            """game_id game_date season_type home_team_id away_team_id team_id
        period_number clock_display_value is_substitution is_field_goal is_made_shot
        is_end_period_heave points_attempted shot_distance is_offensive_rebound is_rebound
        is_deadball_rebound is_driving is_cutting is_turnover possession_number type_text
        is_foul is_timeout is_jump_ball is_free_throw""".split()
        )
        assert fields.issubset(header)
        keys = [
            (i, k)
            for i, k in enumerate(header)
            if k in fields or k.endswith("player_id")
        ]
        for gid, g in groupby(rr, lambda row: row[header.index("game_id")]):
            rows = [{k: r[i] for i, k in keys} for r in g]
            if rows[0]["season_type"] != "2":
                continue
            if gid in seen or any(r["game_date"] > "2026-12-23" for r in rows):
                raise ValueError("Non-contiguous game or cutoff violation")
            seen.add(gid)
            yield gid, rows


def rotation(rows, teams):
    # Require both opening fives and a consistent substitution/shot ledger.
    active = {t: set() for t in teams}
    roster = {t: set() for t in teams}
    for r in rows:
        if yes(r, "is_substitution"):
            t, o, i = r["team_id"], r["sub_out_player_id"], r["sub_in_player_id"]
            if t not in roster or not o or not i:
                return None
            if o not in roster[t]:
                active[t].add(o)
            roster[t].update([o, i])
    if any(len(v) != 5 for v in active.values()):
        return None
    for r in rows:
        t = r["team_id"]
        if yes(r, "is_substitution"):
            o, i = r["sub_out_player_id"], r["sub_in_player_id"]
            if o not in active[t] or i in active[t]:
                return None
            active[t].remove(o)
            active[t].add(i)
        if shot(r):
            if r["shooter_player_id"] not in active.get(t, set()):
                return None
            r["unit"] = frozenset(active[t])
    return roster


def early(rows, i, team, cutoff):
    start = rows[i]
    stops = (
        "is_turnover",
        "is_rebound",
        "is_foul",
        "is_timeout",
        "is_substitution",
        "is_jump_ball",
        "is_free_throw",
    )
    words = (
        "violation",
        "replay",
        "review",
        "challenge",
        "kicked ball",
        "delay of game",
        "delay technical",
    )
    for r in rows[i + 1 :]:
        dt = elapsed(start, r)
        if dt < 0:
            return None
        if dt > cutoff:
            return False
        if shot(r):
            return True if r["team_id"] not in ("", team) else None
        if any(yes(r, k) for k in stops) or any(
            w in r["type_text"].lower() for w in words
        ):
            return None
    return False if seconds(start["clock_display_value"]) >= cutoff else None


def repeats(players):
    n = len(players)
    if n < 2 or not all(players):
        return [0] * 4
    expected = sum(c * (c - 1) for c in Counter(players).values()) / n
    observed = sum(a == b for a, b in zip(players, players[1:]))
    return [observed, n - 1, expected, n - 1]


def extract(rows, team, roster):
    # Each array holds two event sums and their respective denominators.
    data = defaultdict(lambda: np.zeros(4))

    def add(key, first, value, p=""):
        offset = 0 if first else 2
        a = data[key, p]
        a[offset] += value
        a[offset + 1] += 1

    for _, items in groupby(rows, lambda r: r["period_number"]):
        period = list(items)

        def shooters(seq):
            return [
                r["shooter_player_id"] for r in seq if shot(r) and r["team_id"] == team
            ]

        data["TS04_period", ""] += repeats(shooters(period))
        for sub, seq in groupby(period, lambda r: yes(r, "is_substitution")):
            if not sub:
                data["TS04", ""] += repeats(shooters(seq))
        pending = {}
        misses = Counter()
        changes = set()
        for j, r in enumerate(period):
            if r["team_id"] != team:
                continue
            b = period[j + 1] if j + 1 < len(period) else None
            if yes(r, "is_substitution"):
                pending.pop(r["sub_out_player_id"], None)
                pending.pop(r["sub_in_player_id"], None)
                clock = r["clock_display_value"]
                if clock not in changes:
                    changes.add(clock)
                    pair = []
                    for x in period[j + 1 :]:
                        if (
                            yes(x, "is_substitution")
                            and x["clock_display_value"] != clock
                        ):
                            break
                        if shot(x) and x["team_id"] == team:
                            pair.append(x)
                        if len(pair) == 2:
                            break
                    if len(pair) == 2:
                        one, two = pair
                        for key in ["TS02"] + (
                            ["TS02_split"]
                            if one["possession_number"]
                            and two["possession_number"]
                            and one["possession_number"] != two["possession_number"]
                            else []
                        ):
                            add(key, True, made(two))
                            add(key, False, made(one))
            if (
                board(r)
                and yes(r, "is_offensive_rebound")
                and b
                and shot(b)
                and b["team_id"] == team
                and b["shooter_player_id"]
            ):
                who = r["rebound_player_id"]
                same = who == b["shooter_player_id"]
                add("TS01", same, made(b))
                add("TS01_pts", same, int(b["points_attempted"]) * made(b))
                if same:
                    for sec in [1, 2, 3]:
                        add(
                            "PD02" if sec == 2 else "PD02_" + str(sec),
                            0 <= elapsed(r, b) <= sec,
                            made(b),
                            who,
                        )
            if yes(r, "is_turnover") and r["turnover_player_id"]:
                add("PD05", True, False, r["turnover_player_id"])
            if not shot(r):
                continue
            if r["assist_player_id"]:
                add("PD05", True, True, r["assist_player_id"])
            s = r["shooter_player_id"]
            if not s:
                continue
            last = pending.pop(s, None)
            if r["is_end_period_heave"] == "false":
                three = r["points_attempted"] == "3"
                if (
                    last
                    and r["points_attempted"] in ("2", "3")
                    and r["shot_distance"]
                    and elapsed(last, r) >= 0
                ):
                    add("PD01", not made(last), three, s)
                if three and r["is_made_shot"] in ("true", "false"):
                    pending[s] = r
            dist = float(r["shot_distance"] or -1)
            if 0 <= dist <= 5:
                drive = yes(r, "is_driving")
                for key in ["PD03", "PD03_" + ("near" if dist <= 1 else "far")] + (
                    ["PD03_layup"] if "layup" in r["type_text"].lower() else []
                ):
                    add(key, drive, bool(r["block_player_id"]), s)
            if made(r):
                continue
            own = bool(board(b) and b["team_id"] == team)
            if roster:
                for player in roster[team] - {s}:
                    on = player in r["unit"]
                    add("PD04", on, own and b["rebound_player_id"] != player, player)
                    add("PD04_all", on, own, player)
            opposing = bool(board(b) and b["team_id"] not in ("", team))
            add("TS05", yes(r, "is_cutting"), opposing)
            if 0 <= dist <= 5:
                add("TS05_near", yes(r, "is_cutting"), opposing)
            p = r["possession_number"]
            misses[p] += 1
            if not opposing or not p:
                continue
            second = (
                misses[p] == 2
                and j >= 2
                and board(period[j - 1])
                and yes(period[j - 1], "is_offensive_rebound")
                and period[j - 1]["team_id"] == team
                and shot(period[j - 2])
                and period[j - 2]["team_id"] == team
                and not made(period[j - 2])
                and period[j - 1]["possession_number"]
                == period[j - 2]["possession_number"]
                == p
            )
            if misses[p] != 1 and not second:
                continue
            checks = [early(period, j + 1, team, n) for n in (6, 7, 8)]
            if checks[1] is not None:
                add("TS03", second, checks[1])
            if None not in checks:
                for sec, val in enumerate(checks, 6):
                    add("TS03_" + str(sec), second, val)
    for (key, player), a in list(data.items()):
        if key == "PD01":
            data["PD01_pool", player] = a.copy()
            data[key, player] = (
                np.array([a[0] / a[1] - a[2] / a[3], 1.0, 0.0, 0.0])
                if a[1] * a[3]
                else np.zeros(4)
            )
    return data


def value(counts, single):
    a, b, c, d = np.moveaxis(counts, -1, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return a / b if single else a / b - c / d


def followups(groups):
    """Secondary checks defined after the primary comparison. No new tests."""
    totals = defaultdict(list)
    for (team, p), games in groups["PD05"].items():
        if team != NY:
            a, b, _, _ = sum(games.values())
            totals[team].append((a, p, b, team))
    leaders = [max(options) for options in totals.values()]
    assert len(leaders) == 29

    order = sorted(read(SOURCE / "index.csv"), key=lambda g: g["date"])
    halves = []
    for games in (order[:14], order[14:]):
        a = sum((groups["PD03"][NY, OG].get(g["game_id"], np.zeros(4)) for g in games))
        halves.append(a.tolist())
    ast, attempts, _, _ = sum(groups["PD05"][NY, BRUNSON].values())
    return dict(
        fixed_leaders=[(x[3], x[1]) for x in leaders],
        lead_counts=[sum(x[0] for x in leaders), sum(x[2] for x in leaders)],
        higher_leads=sum(int(x[0] / x[2] > ast / attempts) for x in leaders),
        og_split=halves,
    )


def distance_check(rows, team, table):
    for _, seq in groupby(rows, lambda r: r["period_number"]):
        period = list(seq)
        for j, r in enumerate(period):
            if not shot(r) or r["team_id"] != team or not r["shot_distance"]:
                continue
            d = float(r["shot_distance"])
            if d < 0:
                continue
            if r["shooter_player_id"] and d <= 5:
                a = table["PD03"][team, r["shooter_player_id"]][d]
                off = 0 if yes(r, "is_driving") else 2
                a[off] += int(bool(r["block_player_id"]))
                a[off + 1] += 1
            if not made(r):
                a = table["TS05"][team, ""][d]
                off = 0 if yes(r, "is_cutting") else 2
                b = period[j + 1] if j + 1 < len(period) else None
                a[off] += int(bool(board(b) and b["team_id"] not in (team, "")))
                a[off + 1] += 1


def matched(rows):
    common = [(a, b, c, d) for a, b, c, d in rows.values() if b and d]
    n = sum(b for a, b, c, d in common)
    return [sum(a for a, b, c, d in common), n, sum(b * c / d for a, b, c, d in common)]


def aggregate():
    table = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0] * 4)))
    groups = defaultdict(lambda: defaultdict(dict))
    ids = [[], []]
    invalid = [[], []]
    teams = set()
    for gid, rows in season():
        pair = (rows[0]["home_team_id"], rows[0]["away_team_id"])
        teams.update(pair)
        ny = NY in pair
        ids[ny].append(gid)
        roster = rotation(rows, pair)
        if not roster:
            invalid[ny].append(gid)
        for t in ([NY] if ny else pair):
            distance_check(rows, t, table)
            for (key, p), a in extract(rows, t, roster).items():
                if not ny or p == TARGETS[key[:4]]:
                    groups[key][(t, p)][gid] = a
    anchor = json.loads((OUT / "comparisons.json").read_text())["games"]
    assert set(ids[1]) == set(anchor)
    assert set(invalid[1]) == {g for g, r in anchor.items() if r["conflict"]}
    assert len(teams) == 30 and len(ids[0]) == 409
    return groups, ids, invalid, table


def weights(rng, n):
    return rng.multinomial(n, np.full(n, 1 / n), size=DRAWS).astype(float)


def summary(groups, ids, invalid, table):
    secondary = followups(groups)
    leaders = secondary.pop("fixed_leaders")
    secondary["distance"] = {}
    rng = np.random.default_rng(2612)
    w = [weights(rng, len(g)) for g in ids]
    result = {}
    for key, by_person in sorted(groups.items()):
        study = key[:4]
        single = key in ("PD01", "PD05")
        target = (NY, TARGETS[study])
        base = groups[study]
        na, nb = LIMITS.get(study, (1, 1))
        eligible = []
        broad = []
        for entity, games in base.items():
            if entity == target:
                continue
            a, b, c, d = sum(games.values())
            if b and (d or study in ("PD01", "PD05")):
                broad.append(entity)
            if b >= na and d >= nb:
                eligible.append(entity)

        def counts(entities, games):
            arr = np.zeros((len(games), 4))
            loc = {g: i for i, g in enumerate(games)}
            for entity in entities:
                for g, z in by_person.get(entity, {}).items():
                    arr[loc[g]] += z
            return arr

        ny = counts([target], ids[1])
        peer = counts(eligible, ids[0])

        def stat(x):
            return value(x, single)

        x = stat(ny.sum(0))
        y = stat(peer.sum(0))
        dist = np.array(
            [stat(sum(by_person[e].values())) for e in eligible if e in by_person]
        )
        dist = dist[np.isfinite(dist)]
        entries = dict(
            ny=x,
            league=y,
            delta=x - y,
            ny_counts=ny.sum(0).tolist(),
            league_counts=peer.sum(0).tolist(),
            peers=len(dist),
            broad_peers=len(broad),
            broad=stat(counts(broad, ids[0]).sum(0)),
            quartiles=np.percentile(dist, [25, 50, 75]).tolist(),
            positive=int((dist > 0).sum()),
            above=int((dist > x).sum()),
            below=int((dist < x).sum()),
        )
        if key == study:
            bny = stat(w[1] @ ny)
            delta = bny - stat(w[0] @ peer)
            if key == "PD05":
                lead = counts(leaders, ids[0])
                secondary["lead_ci"] = np.percentile(
                    bny - stat(w[0] @ lead), [2.5, 97.5]
                ).tolist()
            if key in table:

                def compare(entity):
                    a, n, c = matched(table[key][entity])
                    return (a - c) / n if n else None

                vals = [
                    compare(entity)
                    for entity in eligible
                    if compare(entity) is not None
                ]
                secondary["distance"][key] = dict(
                    counts=matched(table[key][target]),
                    estimate=compare(target),
                    above=sum(v > compare(target) for v in vals),
                    valid=len(vals),
                    median=float(np.median(vals)),
                )
            entries.update(
                games=int((ny[:, 1] + ny[:, 3] > 0).sum()),
                ci_ny=np.nanpercentile(bny, [2.5, 97.5]).tolist(),
                ci_gap=np.nanpercentile(delta, [2.5, 97.5]).tolist(),
                family=np.nanpercentile(delta, [0.25, 99.75]).tolist(),
                valid_draws=int(np.isfinite(delta).sum()),
                omit_one=[
                    float(f(stat(ny.sum(0) - ny) - y)) for f in (np.nanmin, np.nanmax)
                ],
            )
        result[key] = entries
    return dict(
        secondary=secondary,
        draws=DRAWS,
        game_counts=list(map(len, ids)),
        bad_rotations=list(map(len, invalid)),
        results=result,
    )


def main():
    print("Input hashes", verify())
    groups, ids, invalid, table = aggregate()
    data = summary(groups, ids, invalid, table)
    for k, r in data["results"].items():
        print(
            k,
            "NY",
            np.round(r["ny_counts"], 2),
            "vs",
            r["peers"],
            "units",
            r["positive"],
            "positive",
            r["below"],
            "lower",
            "NY / league / gap / 95 / simultaneous",
            np.round(
                100
                * np.array(
                    [
                        r["ny"],
                        r["league"],
                        r["delta"],
                        *r.get("ci_gap", []),
                        *r.get("family", []),
                    ]
                ),
                1,
            ),
        )
    REPORT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
