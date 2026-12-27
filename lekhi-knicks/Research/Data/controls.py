"""Expanded comparison pools, separate from frozen film targets. No outcome matching."""

import csv
from collections import defaultdict, Counter
from study000 import SOURCE, OUT, read, verify
from film_pairs import candidates
from opportunities import NY


def main():
    verify()
    all_pairs = []
    missing = []
    for game in read(SOURCE / "index.csv"):
        g = game["game_id"]
        if game["date"] > "2026-12-23":
            raise ValueError("Holdout")
        rows = read(SOURCE / "games" / (g + ".csv"))
        idx = {r["id"]: i for i, r in enumerate(rows)}
        shots = [i for i, r in enumerate(rows) if r["is_field_goal"] == "true"]
        prev = dict(zip(shots[1:], shots))
        groups = defaultdict(lambda: [[], []])
        for item in candidates(rows):
            s = item["study"]
            i = idx[item["event"]]
            if s == "TS06":
                if item["between"]:
                    continue
                opener = rows[prev[i]]
                margin = (int(opener["home_score"]) - int(opener["away_score"])) * (
                    1 if opener["home_team_id"] == NY else -1
                ) + int(opener["score_value"])
                key = (
                    s,
                    item["period"],
                    "close"
                    if abs(margin) <= 5
                    else "ahead"
                    if margin > 5
                    else "behind",
                )
                exposed = opener["points_attempted"] == "3"
            else:
                if not item["distance"]:
                    continue
                key = (s, "all", item["distance"])
                exposed = (
                    rows[i][
                        dict(PD03="is_driving", PD07="is_floater", TS05="is_cutting")[s]
                    ]
                    == "true"
                )
            groups[key][0 if exposed else 1].append(i)
        for (study, period, context), (targets, controls) in groups.items():
            for i in targets:
                if not controls:
                    missing.append([g, study, rows[i]["id"]])
                    continue
                j = min(controls, key=lambda j: (abs(i - j), j))
                controls.remove(j)
                all_pairs.append(
                    [g, study, period, context, rows[i]["id"], rows[j]["id"]]
                )
    for file, fields, data in [
        (
            "comparison_pool",
            "game study period matching_context focal comparison",
            all_pairs,
        ),
        ("unpaired", "game study event", missing),
    ]:
        path = OUT / (file + ".csv")
        with path.with_suffix(".tmp").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(fields.split())
            w.writerows(data)
        path.with_suffix(".tmp").replace(path)
        print(file, Counter(x[1] for x in data))


if __name__ == "__main__":
    main()
