"""Second ten exploratory screens. Run from the vault with the local NumPy Python."""

import csv
import json
from collections import Counter, defaultdict
from itertools import groupby
import numpy as np

from league_review import rotation, value, weights, REPORT
from opportunities import BRIDGES, BRUNSON, TOWNS, OG, HART, NY, shot
from comparisons import elapsed, yes, made, board
from study000 import SOURCE, seconds, verify, read

PLAYERS = dict(PD06=TOWNS, PD07=BRUNSON, PD08=BRIDGES, PD09=OG, PD10=HART)
STUDIES = {**PLAYERS, **{f"TS{n:02}": "" for n in range(6, 11)}}
FIELDS = """game_id game_date season_type team_id home_team_id away_team_id period_number
clock_display_value type_text is_field_goal is_made_shot is_end_period_heave points_attempted
shooter_player_id assist_player_id shot_distance is_floater is_free_throw ft_kind ft_trip_id
ft_number ft_attempts score_value scoring_play text is_turnover is_live_ball_turnover
is_steal steal_player_id is_rebound is_deadball_rebound rebound_player_id is_offensive_rebound
is_foul is_timeout is_substitution is_jump_ball sub_in_player_id sub_out_player_id block_player_id""".split()


def games():
    with (SOURCE / "season.csv").open(newline="") as f:
        rr = csv.reader(f)
        names = next(rr)
        cols = [(k, names.index(k)) for k in FIELDS]
        for gid, g in groupby(rr, lambda r: r[names.index("game_id")]):
            rows = [{k: r[i] for k, i in cols} for r in g]
            if rows[0]["season_type"] != "2":
                continue
            if any(r["game_date"] > "2026-12-23" for r in rows):
                raise ValueError("Holdout")
            yield gid, rows


def ordinary(r):
    return shot(r) and r["is_end_period_heave"] == "false"


def steal(r):
    return bool(
        yes(r, "is_turnover")
        and yes(r, "is_live_ball_turnover")
        and yes(r, "is_steal")
        and r["steal_player_id"]
    )


def units(rows, teams):
    if not rotation(rows, teams):
        return False
    # Walk back from a known shot lineup to recover the five at a steal.
    for team in teams:
        first = next(r for r in rows if r["team_id"] == team and shot(r))
        five = set(first["unit"])
        for r in reversed(rows[: rows.index(first)]):
            if r["team_id"] == team and yes(r, "is_substitution"):
                five.remove(r["sub_in_player_id"])
                five.add(r["sub_out_player_id"])
        for r in rows:
            if r["team_id"] == team and yes(r, "is_substitution"):
                five.remove(r["sub_out_player_id"])
                five.add(r["sub_in_player_id"])
            if steal(r) and r["team_id"] in teams and r["team_id"] != team:
                r["steal_unit"] = frozenset(five)
    return True


def interruption(period, j):
    for x in period[j + 1 :]:
        dt = elapsed(period[j], x)
        if dt < 0 or dt > 8:
            return None, None
        if shot(x) or yes(x, "is_turnover"):
            return x, dt
        if any(
            yes(x, k)
            for k in (
                "is_substitution",
                "is_timeout",
                "is_foul",
                "is_rebound",
                "is_jump_ball",
                "is_free_throw",
            )
        ) or any(
            w in x["type_text"].lower()
            for w in (
                "review",
                "replay",
                "violation",
                "challenge",
                "kicked ball",
                "delay",
            )
        ):
            break
    return None, None


def reverse_edges(edges):
    """Observed returns and opportunities, then shuffle expectations."""
    n = len(edges)
    if n < 2:
        return {}
    count = Counter(edges)
    result = defaultdict(lambda: np.zeros(4))
    for (a, b), (c, d) in zip(edges, edges[1:]):
        result[a][:2] += [int(a == d and b == c), 1]
    for (a, b), m in count.items():
        result[a][2:] += [m * count[b, a] / n, m * (n - 1) / n]
    return result


def free_pair(seq):
    if len(seq) != 2:
        return None
    (i, a), (j, b) = seq
    if (a["ft_number"], b["ft_number"]) != ("1", "2"):
        return None
    for r in (a, b):
        if r["score_value"] not in ("0", "1"):
            return None
        hit = r["score_value"] == "1"
        if (
            hit != yes(r, "scoring_play")
            or ("makes" if hit else "misses") not in r["text"].lower()
        ):
            return None
    return a["score_value"] == "0", b["score_value"] == "1", j == i + 1


def screen(rows, t, opponent, clean, log):
    out = defaultdict(lambda: np.zeros(4))

    def add(k, arm, y, p="", alt=False):
        if k.startswith("PD") and not p:
            return
        off = 0 if arm else 2
        out[k, p, alt][off : off + 2] += [float(y), 1]

    for q, g in groupby(rows, lambda r: r["period_number"]):
        period = list(g)
        trips = defaultdict(list)
        attempts = [j for j, r in enumerate(period) if shot(r)]
        nextshot = dict(zip(attempts, attempts[1:]))
        edges = []
        stint = []
        pending = [{}, {}]
        run = 0
        anchor = False

        def relay(seq, alt):
            for p, a in reverse_edges(seq).items():
                out["PD10", p, alt] += a

        for j, r in enumerate(period):
            team = r["team_id"]
            own = team == t
            p = r["shooter_player_id"]
            clock = seconds(r["clock_display_value"])
            b = period[j + 1] if j + 1 < len(period) else None
            if yes(r, "is_substitution"):
                relay(stint, True)
                stint = []
                pending[0].clear()
                for key in ("sub_in_player_id", "sub_out_player_id"):
                    pending[1].pop(r[key], None)
            if (
                own
                and yes(r, "is_free_throw")
                and r["ft_attempts"] == "2"
                and r["ft_kind"] == "regular"
            ):
                trips[p, r["ft_trip_id"]].append((j, r))
            take = team == opponent and steal(r)
            rebound = own and board(r) and r["is_offensive_rebound"] == "false"
            if take or rebound:
                if clock < 8:
                    log["short_clock"] += 1
                else:
                    nxt, dt = interruption(period, j)
                    usable = (
                        take
                        and clean
                        and r["steal_player_id"] in r.get("steal_unit", ())
                    )
                    if take and not usable:
                        log["unusable_steals"] += 1
                    for alt, limit in [(False, 8), (True, 6)]:
                        event = nxt if nxt and dt <= limit else None
                        lost = bool(event and event["team_id"] == t and steal(event))
                        add("TS08", take, lost, alt=alt)
                        if usable:
                            shooter = (
                                event["shooter_player_id"]
                                if event and event["team_id"] == t and ordinary(event)
                                else ""
                            )
                            for player in r["steal_unit"]:
                                add(
                                    "PD09",
                                    player == r["steal_player_id"],
                                    player == shooter,
                                    player,
                                    alt,
                                )
            if not shot(r):
                continue
            if made(r):
                run = run + 1 if team == opponent else 0
            if own and not anchor and int(q) <= 3 and 22 <= clock <= 36:
                anchor = True
                other = next(
                    (k for k in attempts if k > j and period[k]["team_id"] == opponent),
                    None,
                )
                ret = next(
                    (
                        period[k]
                        for k in attempts
                        if other is not None and k > other and period[k]["team_id"] == t
                    ),
                    None,
                )
                add("TS09", clock >= 29, ret is not None)
                if ordinary(r):
                    add("TS09", clock >= 29, bool(ret and ordinary(ret)), alt=True)
            if not ordinary(r):
                continue
            if own:
                dist = float(r["shot_distance"] or -1)
                if r["points_attempted"] == "2" and 5 <= dist <= 14:
                    add("PD07", yes(r, "is_floater"), made(r), p)
                    if 7 <= dist <= 12:
                        add("PD07", yes(r, "is_floater"), made(r), p, True)
                for alt, since in enumerate(pending):
                    n = since.get(p, 0)
                    if n:
                        add("PD08", n >= 4, r["points_attempted"] == "3", p, bool(alt))
                    for u in since:
                        since[u] += 1
                    if p:
                        since[p] = 0
                a = r["assist_player_id"]
                if made(r) and a and p and a != p:
                    edges.append((a, p))
                    stint.append((a, p))
            elif team == opponent:
                if not made(r) and 0 <= float(r["shot_distance"] or -1) <= 5:
                    recover = board(b) and b["team_id"] == t
                    add("TS07", bool(r["block_player_id"]), recover)
                    if board(b):
                        add("TS07", bool(r["block_player_id"]), recover, alt=True)
                if not made(r):
                    continue
                x = period[nextshot[j]] if j in nextshot else None
                if not x or x["team_id"] != t or not ordinary(x):
                    log["no_reply"] += 1
                    continue
                three = r["points_attempted"] == "3"
                add("TS06", three, x["points_attempted"] == "3")
                if clock > 120:
                    add("TS06", three, x["points_attempted"] == "3", alt=True)
                if run >= 2:
                    timeout = yes(b, "is_timeout") and b["team_id"] == t
                    pts = int(x["score_value"])
                    add("TS10", timeout, pts)
                    if run == 2:
                        add("TS10", timeout, pts, alt=True)
        relay(edges, False)
        relay(stint, True)
        for (player, trip), seq in trips.items():
            result = free_pair(seq)
            if trip and player and result is not None:
                miss, hit, adjacent = result
                add("PD06", miss, hit, player)
                if adjacent:
                    add("PD06", miss, hit, player, True)
            else:
                log["unpaired_ft_rows"] += len(seq)
    return out


def collect():
    ids = [[], []]
    counts = defaultdict(lambda: defaultdict(dict))
    logs = [Counter(), Counter()]
    for gid, rows in games():
        teams = [rows[0][k + "_team_id"] for k in ("home", "away")]
        ny = int(NY in teams)
        if gid in ids[ny]:
            raise ValueError("Noncontiguous input")
        ids[ny].append(gid)
        clean = units(rows, teams)
        logs[ny]["rotation_conflicts"] += int(not clean)
        for t, opp in (teams, teams[::-1]):
            if ny and t != NY:
                continue
            for (k, p, alt), arr in screen(rows, t, opp, clean, logs[ny]).items():
                if not ny or p == STUDIES[k]:
                    counts[k, alt][t, p][gid] = arr
    assert set(ids[1]) == {r["game_id"] for r in read(SOURCE / "index.csv")}
    assert len(ids[0]) == 409 and set(ids[0]).isdisjoint(ids[1])
    return counts, ids, logs


def diff(a):
    return value(a, False)


def limits(arr, pts):
    v = arr[np.isfinite(arr)]
    return np.percentile(v, pts).tolist() if len(v) else None


def analyze(counts, ids, logs):
    rng = np.random.default_rng(2613)
    w = [weights(rng, len(g)) for g in ids]
    results = {}
    for key, p in STUDIES.items():
        primary = counts[key, False]
        target = (NY, p)

        def eligible(minimum):
            return [
                u
                for u, by_game in primary.items()
                if u != target and min(sum(by_game.values())[1::2]) >= minimum
            ]

        peers = eligible(5 if p else 1)
        broad = eligible(2 if p else 1)

        def matrix(people, ny, alt=False):
            idx = {g: i for i, g in enumerate(ids[ny])}
            m = np.zeros((len(idx), 4))
            for u in people:
                for gid, arm in counts[key, alt].get(u, {}).items():
                    m[idx[gid]] += arm
            return m

        def number(x):
            return float(x) if np.isfinite(x) else None

        def compare(alt):
            nx = matrix([target], 1, alt)
            px = matrix(peers, 0, alt)
            a, b = nx.sum(0), px.sum(0)
            return dict(
                ny=a.tolist(),
                league=b.tolist(),
                contrast=number(diff(a)),
                benchmark=number(diff(b)),
                gap=number(diff(a) - diff(b)),
            )

        ny, peer = matrix([target], 1), matrix(peers, 0)
        a = ny.sum(0)
        new = compare(False)
        peer_rates = np.array([diff(sum(primary[u].values())) for u in peers])
        nydraws = diff(w[1] @ ny)
        draws = nydraws - diff(w[0] @ peer)
        valid = int(np.isfinite(draws).sum())
        low = min(a[1::2]) < 5 or valid < 0.99 * len(draws)
        new.update(
            alt=compare(True),
            peers=len(peers),
            expanded_count=len(broad),
            expanded=number(diff(matrix(broad, 0).sum(0))),
            above=int((peer_rates > diff(a) + 1e-12).sum()),
            below=int((peer_rates < diff(a) - 1e-12).sum()),
            peer_quartiles=limits(peer_rates, [25, 50, 75]),
            ny_games=int(np.any(ny[:, 1::2] > 0, axis=1).sum()),
            by_arm_games=np.count_nonzero(ny[:, 1::2], axis=0).tolist(),
            omit_one=limits(diff(a - ny) - new["benchmark"], [0, 100]),
            valid=valid,
            sparse=bool(low),
            ci95=limits(draws, [2.5, 97.5]),
            wide=limits(draws, [0.25, 99.75]),
        )
        results[key] = new
    return dict(
        seed=2613,
        draws=len(w[1]),
        games=[len(g) for g in ids],
        checks=logs,
        results=results,
    )


def main():
    print("Hashes", verify())
    data = analyze(*collect())
    dest = REPORT.with_name("second.json")
    dest.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    for k, v in data["results"].items():
        print(
            k,
            np.round(v["ny"], 2),
            v["peers"],
            "NY, league, gap, wider bounds, alternative gap",
            [
                round(x, 4) if x is not None else None
                for x in [
                    v["contrast"],
                    v["benchmark"],
                    v["gap"],
                    *(v["wide"] or []),
                    v["alt"]["gap"],
                ]
            ],
            "sparse" if v["sparse"] else "",
        )


if __name__ == "__main__":
    main()
