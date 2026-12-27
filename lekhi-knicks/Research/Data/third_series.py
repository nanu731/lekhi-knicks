"""Frozen Knicks screens. Output stays private. No network, publication or film."""

import csv
import json
from itertools import groupby
from collections import Counter, defaultdict
from study000 import SOURCE, OUT, seconds, verify
from opportunities import NY, OG, HART, TOWNS, BRIDGES, BRUNSON
from comparisons import yes, board, shot, made
from league_review import rotation
import numpy as np

FIELDS = """game_id game_date season_type home_team_id away_team_id team_id id period_number
clock_display_value home_score away_score is_substitution sub_in_player_id sub_out_player_id
is_field_goal is_made_shot shooter_player_id is_end_period_heave shot_family shot_distance
points_attempted coordinate_x_raw coordinate_y_raw assist_player_id is_rebound rebound_player_id
is_deadball_rebound is_offensive_rebound is_free_throw ft_attempts ft_number ft_kind ft_trip_id
is_foul foul_class foul_player_id team_fouls_period is_intentional_foul is_turnover
turnover_type_std turnover_player_id is_live_ball_turnover is_jump_ball is_timeout
score_value shooter_player_name is_technical in_penalty""".split()


def games():
    with (SOURCE / "season.csv").open(newline="") as f:
        rr = csv.reader(f)
        names = next(rr)
        ix = [(k, names.index(k)) for k in FIELDS]
        seen = set()
        for g, group in groupby(rr, lambda x: x[names.index("game_id")]):
            rows = [{k: x[i] for k, i in ix} for x in group]
            if rows[0]["season_type"] != "2":
                continue
            if g in seen or any(r["game_date"] > "2026-12-23" for r in rows):
                raise ValueError(g)
            seen.add(g)
            for r in rows:
                r["sec"] = seconds(r["clock_display_value"])
                r["q"] = int(r["period_number"])
                margin = int(r["home_score"]) - int(r["away_score"])
                if shot(r):
                    margin -= (1 if r["team_id"] == r["home_team_id"] else -1) * int(
                        r["score_value"]
                    )
                r["margin"] = abs(margin)
            yield g, rows


def units(rows, teams):
    if not rotation(rows, teams):
        return None
    active = {}
    for t in teams:
        i = next(i for i, r in enumerate(rows) if shot(r) and r["team_id"] == t)
        a = set(rows[i]["unit"])
        for r in reversed(rows[:i]):
            if r["team_id"] == t and yes(r, "is_substitution"):
                a.remove(r["sub_in_player_id"])
                a.add(r["sub_out_player_id"])
        active[t] = a
    return active


def band(r):
    return int(r["margin"] <= 10)


def lineup(players):
    if BRUNSON in players:
        return "on"
    return ("B" if BRIDGES in players else "") + (
        "O" if OG in players else ""
    ) or "neither"


def trip(seq, i, t):
    # Reject ambiguous same-clock calls. Require all attempts from one ordinary trip.
    a = seq[i]
    q = []
    for r in seq[i + 1 :]:
        if r["sec"] != a["sec"] or yes(r, "is_foul") or shot(r):
            break
        if yes(r, "is_free_throw"):
            q.append(r)
    if not q or any(
        r["team_id"] == t
        or r["ft_kind"] != "regular"
        or not r["ft_trip_id"]
        or r["ft_trip_id"] != q[0]["ft_trip_id"]
        or r["ft_attempts"] != str(len(q))
        or r["ft_number"] != str(j + 1)
        for j, r in enumerate(q)
    ):
        return 0
    return len(q)


def early(seq, i, t):
    for r in seq[i + 1 :]:
        dt = seq[i]["sec"] - r["sec"]
        if dt < 0 or dt > 8:
            return 0
        if shot(r):
            return int(r["score_value"]) if r["team_id"] != t else 0
        if any(
            yes(r, k)
            for k in (
                "is_foul",
                "is_timeout",
                "is_turnover",
                "is_jump_ball",
                "is_free_throw",
                "is_substitution",
                "is_rebound",
            )
        ):
            break
    return 0


def retained(seq, i, t):
    # Only credit a clearly linked first field goal before any interruption.
    for r in seq[i + 1 :]:
        if shot(r):
            return int(r["score_value"]) if r["team_id"] == t else 0
        if any(
            yes(r, k)
            for k in (
                "is_foul",
                "is_turnover",
                "is_jump_ball",
                "is_free_throw",
                "is_rebound",
            )
        ):
            break
    return 0


def zone(r):
    try:
        x, y = float(r["coordinate_x_raw"]), float(r["coordinate_y_raw"])
    except ValueError:
        return "unknown"
    if not (0 <= x <= 50 and -5 <= y <= 47):
        return "unknown"
    if y <= 9 and (x <= 3 or x >= 47):
        return "low" if x <= 3 else "high"
    return "arc"


def process(g, rows):
    a = rows[0]
    teams = [a["away_team_id"], a["home_team_id"]]
    active = units(rows, teams)
    p = defaultdict(Counter)
    d = {t: Counter() for t in teams}
    fouls = Counter()
    events = []
    pairs = []
    shots = defaultdict(Counter)
    names = {}
    late = []
    close = 1
    for period, group in groupby(rows, lambda r: r["q"]):
        seq = list(group)
        last = 720 if period <= 4 else 300
        exits = {}
        back = {}
        four = {}
        used = set()
        count = Counter()
        for i, r in enumerate(seq):
            t = r["team_id"]
            clock = r["sec"]
            sh = r["shooter_player_id"]
            b = seq[i + 1] if i + 1 < len(seq) else None
            if active:
                delta = last - clock
                if delta < 0:
                    raise ValueError(("clock", g))
                if delta:
                    for side in teams:
                        for who in active[side]:
                            p[side, who]["min"] += delta / 60
                        if side == NY:
                            base = lineup(active[NY])
                            d[side][base + "min"] += delta / 60
                            d[side][
                                base
                                + str(int(TOWNS in active[NY]))
                                + str(close)
                                + "min"
                            ] += delta / 60
                if yes(r, "is_substitution"):
                    x, y = r["sub_out_player_id"], r["sub_in_player_id"]
                    active[t].remove(x)
                    active[t].add(y)
                    exits[x] = clock
                    back.pop(x, None)
                    if y in exits and exits[y] > clock:
                        back[y] = [int(exits[y] - clock >= 240), 0]
                        p[t, y]["returns"] += 1
            last = clock
            close = int(abs(int(r["home_score"]) - int(r["away_score"])) <= 10)
            if t not in teams:
                continue
            opp = teams[1] if t == teams[0] else teams[0]
            if sh and r["shooter_player_name"]:
                names[sh] = r["shooter_player_name"]
            if yes(r, "is_free_throw") and r["ft_kind"] == "regular":
                p[t, sh]["fta"] += 1
                p[t, sh]["ftm"] += int(r["score_value"])
                if (
                    t == NY
                    and active
                    and period >= 4
                    and clock <= 120
                    and r["ft_number"] == "1"
                    and r["ft_attempts"] == "2"
                    and r["ft_trip_id"]
                ):
                    second = next(
                        (
                            x
                            for x in seq[i + 1 :]
                            if x["ft_trip_id"] == r["ft_trip_id"]
                            and x["ft_number"] == "2"
                            and x["shooter_player_id"] == sh
                            and x["sec"] == clock
                            and x["ft_kind"] == "regular"
                        ),
                        None,
                    )
                    before = abs(
                        (int(r["home_score"]) - int(r["away_score"]))
                        - (1 if a["home_team_id"] == NY else -1) * int(r["score_value"])
                    )
                    if second and before <= 5 and sh in active[t]:
                        late.append(
                            (
                                sorted(active[t]),
                                sh,
                                int(r["score_value"]) + int(second["score_value"]),
                            )
                        )
                if r["score_value"] == "0" and r["ft_number"] == r["ft_attempts"]:
                    d[opp]["miss"] += 1
                    if board(b) and b["team_id"] in teams:
                        won = b["team_id"] == t
                        d[opp]["live"] += 1
                        d[opp]["extra"] += won
                        d[opp]["pts"] += retained(seq, i + 1, t) if won else 0
                        events.append((opp, sh, int(won)))
            if (
                shot(r)
                and r["is_end_period_heave"] == "false"
                and r["points_attempted"] == "3"
            ):
                # Shot coordinates do not depend on reconstructing the ten players.
                p[t, sh][zone(r)] += 1
                shots[t, sh]["a"] += 1
                shots[t, sh]["m"] += made(r)
            if yes(r, "is_foul") and r["foul_class"] not in ("offensive", "charge"):
                kind = r["foul_class"]
                val = int(r["team_fouls_period"] or 0)
                previous = count[t]
                count[t] = val
                if (
                    period <= 4
                    and not yes(r, "is_intentional_foul")
                    and kind == "personal"
                ):
                    if clock <= 120:
                        if t in four and yes(r, "in_penalty") and trip(seq, i, t) == 2:
                            d[t]["late_awards"] += 2
                    elif previous == 3 and val == 4 and not trip(seq, i, t):
                        four[t] = (int(clock >= 240), band(r))
                        d[t]["open"] += 1
                    elif t in four and val >= 5:
                        n = trip(seq, i, t)
                        if n == 2:
                            d[t]["bonus"] += n
                            d[t]["on_fifth"] += int(val == 5)
                            d[t]["confirmed"] += int(yes(r, "in_penalty"))
            if not active:
                continue
            groupname = lineup(active[t]) if t == NY else ""
            if board(r):
                p[t, r["rebound_player_id"]]["reb"] += 1
            if shot(r) and r["is_end_period_heave"] == "false":
                if r["assist_player_id"]:
                    p[t, r["assist_player_id"]]["ast"] += 1
                three = r["points_attempted"] == "3"
                rim = 0 <= float(r["shot_distance"] or -1) <= 5
                if three:
                    p[t, sh]["3"] += 1
                    p[t, sh]["3m"] += made(r)
                if t == NY:
                    for pref in [
                        groupname,
                        groupname + str(int(TOWNS in active[t])) + str(band(r)),
                    ]:
                        d[t][pref + "att"] += 1
                        d[t][pref + "3"] += three
                        d[t][pref + "rim"] += rim
                if sh in back and r["shot_family"] == "jump_shot":
                    rest, n = back[sh]
                    back[sh][1] += 1
                    if n < 2:
                        p[t, sh][f"jump{rest}{n}"] += 1
                        p[t, sh][f"hit{rest}{n}"] += made(r)
                        pairs.append(
                            (sh, n, rest, (period, three, band(r)), int(made(r)))
                        )
            if yes(r, "is_turnover"):
                if t == NY:
                    d[t][groupname + "to"] += 1
                    d[t][
                        groupname + str(int(TOWNS in active[t])) + str(band(r)) + "to"
                    ] += 1
                who = r["turnover_player_id"]
                p[t, who]["allto"] += 1
                p[t, who]["dead"] += r["is_live_ball_turnover"] == "false"
                for label, key in [("pass", "bad_pass"), ("handle", "lost_ball")]:
                    if key in r["turnover_type_std"]:
                        p[t, who][label + "all"] += 1
                        if yes(r, "is_live_ball_turnover"):
                            p[t, who][label] += 1
                            p[t, who][label + "pts"] += early(seq, i, t)
            if not yes(r, "is_foul"):
                continue
            who = r["foul_player_id"]
            kind = r["foul_class"]
            if kind not in ("technical", "double_technical") and not yes(
                r, "is_technical"
            ):
                fouls[who] += 1
            if kind in ("offensive", "charge"):
                p[t, who]["off"] += 1
                p[t, who]["charges"] += kind == "charge"
                z = next(
                    (
                        x
                        for x in seq
                        if x["sec"] == clock
                        and x["team_id"] == t
                        and x["turnover_player_id"] == who
                        and x["turnover_type_std"] == "offensive_foul"
                        and x["id"] not in used
                    ),
                    None,
                )
                if z:
                    used.add(z["id"])
                    p[t, who]["paired"] += 1
                    p[t, who]["threshold"] += fouls[who] == (3 if period < 3 else 5)
                continue
            if kind == "shooting":
                n = trip(seq, i, t)
                p[t, who]["sf" + str(n)] += 1
        for t, (earlyflag, close) in four.items():
            key = "cell" + str(earlyflag) + str(close)
            d[t][key] += 1
            d[t][key + "ft"] += d[t]["bonus"] - d[t]["assigned"]
            d[t]["assigned"] = d[t]["bonus"]
    return dict(
        game=g,
        date=a["game_date"],
        teams=teams,
        valid=bool(active),
        p=p,
        d=d,
        events=events,
        pairs=pairs,
        names=names,
        late=late,
        shots=shots,
    )


def rate(x, n):
    return x / n if n else None


def screen(rows, opps, scale=1):
    # Each game contributes a numerator and denominator for each arm.
    arr = np.asarray(rows, dtype=float)

    def value(v):
        x, n, y, m = v.T
        with np.errstate(divide="ignore", invalid="ignore"):
            return scale * (x / n - y / m)

    def finite(a):
        return a[np.isfinite(a)]

    def bounds(a):
        z = finite(a)
        return [min(z), max(z)] if len(z) else []

    sums = arr.sum(axis=0)
    rng = np.random.default_rng(331)
    boots = finite(
        value(
            np.einsum(
                "ij,jk->ik",
                rng.multinomial(len(arr), np.full(len(arr), 1 / len(arr)), 20000),
                arr,
            )
        )
    )
    diff = value(sums)
    return dict(
        counts=sums.tolist(),
        gap=float(diff) if np.isfinite(diff) else None,
        contributing=int(((arr[:, 1] + arr[:, 3]) > 0).sum()),
        valid=len(boots),
        interval=np.quantile(boots, [0.0025, 0.9975]).tolist()
        if len(boots) >= 19000
        else [],
        omit_game=bounds(value(sums - arr)),
        omit_opponent=bounds(
            value(
                np.array(
                    [arr[np.array(opps) != o].sum(axis=0) for o in sorted(set(opps))]
                )
            )
        ),
    )


def common(a, b):
    # Overlap only, weighted by smaller sample in each stratum.
    w = x = y = 0
    for k in sorted(a.keys() & b.keys()):
        u, v = a[k]
        i, j = b[k]
        n = min(v, j)
        if n:
            w += n
            x += n * u / v
            y += n * i / j
    return [w, rate(x - y, w)]


def vector(c, keys):
    return [c[k] for k in keys.split()]


def pool(rows):
    total = Counter()
    for c in rows:
        total.update(c)
    return total


def workout(c):
    return [c[k] for k in ("low", "high", "arc")]


def mix(v):
    return [x / sum(v) for x in v] if sum(v) else []


def variation(a, b):
    return (
        sum(abs(x - y) for x, y in zip(mix(a), mix(b))) / 2
        if sum(a) and sum(b)
        else None
    )


def forecast(allgames):
    history = defaultdict(list)
    names = {}
    out = []
    for g in allgames:
        names.update(g["names"])
        for t in g["teams"]:
            current = {
                who: c for (team, who), c in g["shots"].items() if team == t and who
            }
            prev = history[t][-5:]
            if prev and prev[-1][0] >= g["date"]:
                raise ValueError("Same-day lookahead")
            if len(prev) == 5 and t != NY:
                recent = defaultdict(Counter)
                for _, cs in prev:
                    for p, c in cs.items():
                        recent[p].update(c)

                def top(key):
                    return sorted(recent, key=lambda p: (-recent[p][key], p))[:3]

                def covered(key):
                    return sum(current.get(p, Counter())["a"] for p in top(key))

                n = sum(c["a"] for c in current.values())
                out.append(
                    (
                        NY in g["teams"],
                        t,
                        [covered("a"), n, covered("m"), n],
                        [[names.get(p, p) for p in top(k)] for k in "am"],
                        g["date"],
                    )
                )
            history[t].append((g["date"], current))
    ny = [x for x in out if x[0]]
    league = np.sum([x[2] for x in out if not x[0]], axis=0).tolist()
    return dict(
        primary=screen([x[2] for x in ny], [x[1] for x in ny], 100),
        league=league,
        latest=list(ny[-1][2:]),
        ties=sum(set(x[3][0]) == set(x[3][1]) for x in ny),
    )


def estimate(c):
    return (c["ftm"] + 15.6) / (c["fta"] + 20)


def receivers(ny, opps):
    history = defaultdict(Counter)
    rows = []
    late = []
    names = {}
    for i, g in enumerate(ny):
        names.update(g["names"])
        if i == 19:
            fixed = {k: v.copy() for k, v in history.items()}
        if i >= 19:
            s = [0.0, 0, 0.0, 0]
            for (t, p), c in sorted(g["p"].items()):
                if t != NY or not c["fta"]:
                    continue
                for h, j in [(fixed, 0), (history, 2)]:
                    pred = estimate(h.get(p, Counter()))
                    s[j] += c["ftm"] * (1 - pred) ** 2 + (c["fta"] - c["ftm"]) * pred**2
                    s[j + 1] += c["fta"]
            rows.append(s)
            for unit, who, m in g["late"]:

                def rank(h):
                    return sorted(
                        unit, key=lambda p: (-estimate(h.get(p, Counter())), p)
                    )

                late.append(
                    dict(
                        date=g["date"],
                        shooter=names[who],
                        made=m,
                        fixed=names.get(rank(fixed)[0]),
                        rolling=[
                            [
                                names.get(p, p),
                                2 * estimate(history[p]),
                                history[p]["fta"],
                            ]
                            for p in rank(history)
                        ],
                    )
                )
        for (t, p), c in sorted(g["p"].items()):
            if t == NY:
                history[p].update(c)
    return dict(
        primary=screen(rows, opps[19:]),
        late=late,
        all_late=sum(len(g["late"]) for g in ny),
        valid_last=sum(g["valid"] for g in ny[19:]),
    )


def analyze():
    hashes = verify()
    gs = sorted([process(g, r) for g, r in games()], key=lambda g: g["date"])
    ny = [g for g in gs if NY in g["teams"]]
    other = [g for g in gs if NY not in g["teams"]]
    opps = [next(t for t in g["teams"] if t != NY) for g in ny]
    if (hashes, len(ny), len(other)) != (31, 29, 409):
        raise ValueError("Recheck freeze")

    def person(who):
        return [g["p"].get((NY, who), Counter()) for g in ny]

    peer = defaultdict(Counter)
    for g in other:
        if g["valid"]:
            for (_, who), c in g["p"].items():
                if who:
                    peer[who].update(c)

    def role(k, n):
        return {
            p for p, c in peer.items() if c["min"] >= 400 and c[k] * 36 >= n * c["min"]
        }

    guards, bigs, wings = role("ast", 4), role("reb", 7), role("3", 3)

    def contrast(rows, a, b, d, scale):
        return screen([[c[a], c[d], c[b], c[d]] for c in rows], opps, scale)

    def compare(rows, group, keys):
        return dict(
            ny=vector(pool(rows), keys),
            peers=vector(pool(peer[p] for p in sorted(group)), keys),
            players=len(group),
            keys=keys,
            early=vector(pool(rows[:19]), keys),
            late=vector(pool(rows[19:]), keys),
        )

    r = dict(
        freeze=[
            hashes,
            len(ny),
            len(other),
            sum(g["valid"] for g in ny),
            sum(g["valid"] for g in other),
        ]
    )
    br = person(BRUNSON)
    kt = person(TOWNS)
    og = person(OG)
    mb = person(BRIDGES)
    jh = person(HART)
    r["PD11"] = dict(
        **compare(
            br, guards, "min allto dead pass handle passpts handlepts passall handleall"
        ),
        primary=contrast(br, "pass", "handle", "min", 100),
        cost=contrast(br, "passpts", "handlepts", "min", 100),
    )
    base = compare(kt, bigs, "min off charges paired threshold")
    ref = base["peers"][3] / base["peers"][0]
    r["PD12"] = dict(
        **base,
        primary=screen(
            [[c["paired"], c["min"], c["min"] * ref, c["min"]] for c in kt], opps, 36
        ),
    )
    base = compare(jh, wings, "low high arc unknown")
    train, test = base["early"][:3], base["late"][:3]
    # Fix peer eligibility on validated minutes, then restore all available locations.
    base["peers"] = vector(
        pool(c for g in other for (_, who), c in g["p"].items() if who in wings),
        base["keys"],
    )
    restricted = workout(pool([c for c, g in zip(jh[19:], ny[19:]) if g["valid"]]))

    def omit_gain(skip):
        sample = workout(pool([c for c, o in zip(jh[19:], opps[19:]) if o != skip]))
        return 100 * (variation([1] * 3, sample) - variation(train, sample))

    counts = np.asarray([workout(c) for c in jh[19:]])
    draws = np.random.default_rng(331).multinomial(10, [0.1] * 10, 20000) @ counts
    ok = draws[draws.sum(axis=1) > 0]
    shares = ok / ok.sum(axis=1)[:, None]
    gains = (np.abs(shares - 1 / 3) - np.abs(shares - mix(train))).sum(axis=1) * 50
    r["PD13"] = dict(
        restricted_errors=[variation(x, restricted) for x in [train, [1] * 3]],
        omit_gain=[omit_gain(o) for o in sorted(set(opps[19:]))],
        gain_interval=np.quantile(gains, [0.0025, 0.9975]).tolist(),
        valid=len(ok),
        **base,
        errors=[variation(x, test) for x in [train, [1] * 3, base["peers"][:3]]],
        omit=[
            variation(
                train,
                workout(pool([c for c, o in zip(jh[19:], opps[19:]) if o != skip])),
            )
            for skip in sorted(set(opps[19:]))
        ],
    )
    base = compare(og, wings, "min sf0 sf1 sf2 sf3")

    def awarded(c):
        return c["sf1"] + 2 * c["sf2"] + 3 * c["sf3"]

    m, _, a, b, c = base["peers"]
    ref = (a + 2 * b + 3 * c) / m
    r["PD14"] = dict(
        **base,
        primary=screen(
            [[awarded(c), c["min"], c["min"] * ref, c["min"]] for c in og], opps, 36
        ),
    )

    def matches(sample, players, n):
        cells = [defaultdict(lambda: [0, 0]) for _ in range(2)]
        for g in sample:
            for who, j, rest, key, hit in g["pairs"]:
                if j == n and who in players:
                    z = cells[rest][key]
                    z[0] += hit
                    z[1] += 1
        return common(*cells[::-1])

    r["PD15"] = dict(
        **compare(
            mb, wings, "returns hit10 jump10 hit00 jump00 hit11 jump11 hit01 jump01"
        ),
        primary=screen([vector(c, "hit10 jump10 hit00 jump00") for c in mb], opps, 100),
        matched=[matches(ny, {BRIDGES}, n) for n in range(2)],
        controls=[matches(other, wings, n) for n in range(2)],
    )
    team = [g["d"][NY] for g in ny]
    league = pool(c for g in other for c in g["d"].values())

    def shooter(sample):
        cells = defaultdict(lambda: [0, 0])
        for g in sample:
            for t, sh, win in g["events"]:
                if t == NY or NY not in g["teams"]:
                    z = cells[sh]
                    z[0] += win
                    z[1] += 1
        return cells

    def club(keys, num, den, scale):
        ref = league[num] / league[den] if league[den] else 0
        return dict(
            keys=keys,
            ny=vector(pool(team), keys),
            league=vector(league, keys),
            primary=screen(
                [[c[num], c[den], ref * c[den], c[den]] for c in team], opps, scale
            ),
        )

    r["TS11"] = dict(
        **club("miss live extra pts", "extra", "live", 100),
        matched=common(shooter(ny), shooter(other)),
    )

    def cells(c):
        return {
            k: (c[k + "ft"], c[k]) for k in ("cell00", "cell01", "cell10", "cell11")
        }

    r["TS12"] = dict(
        **club("open bonus confirmed late_awards on_fifth", "bonus", "open", 1),
        matched=common(cells(pool(team)), cells(league)),
    )
    units_ = ["B", "O", "BO", "neither", "on"]

    def strata(c, p, num="3", den="att"):
        return {k: (c[p + k + num], c[p + k + den]) for k in ("00", "01", "10", "11")}

    r["TS13"] = dict(
        units={
            k: [pool(team)[k + v] for v in ("min", "att", "3", "rim", "to")]
            for k in units_
        },
        primary=screen([vector(c, "B3 Batt O3 Oatt") for c in team], opps, 100),
        rim=[common(strata(c, "B", "rim"), strata(c, "O", "rim")) for c in team],
        turnovers=[
            common(strata(c, "B", "to", "min"), strata(c, "O", "to", "min"))
            for c in team
        ],
        within=[common(strata(c, "B"), strata(c, "O")) for c in team],
    )
    r["TS14"] = forecast(gs)
    r["TS15"] = receivers(ny, opps)
    return r


if __name__ == "__main__":
    report = analyze()
    (OUT.parent / "Reports" / "third.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
