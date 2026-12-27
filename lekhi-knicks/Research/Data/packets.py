"""Create two independent blank review forms. No media, labels, scores or predicted outcomes."""

import csv
import hashlib
import json
import random
from collections import defaultdict
from study000 import OUT, read

FIELDS = "packet lead_in clock_confidence coverage control pressure first_available_option decision alternative uncertainty elapsed_seconds".split()


def generate():
    grouped = defaultdict(list)
    rows = read(OUT / "shortlist.csv")
    for x in rows:
        if x["selected"] == "True":
            grouped[(x["game"], x["event"])].append(x)
    if len(grouped) != 331:
        raise ValueError("Target set changed")
    src = OUT / "anchors.csv"
    seen = {x["event"] for x in read(src)}
    seen.update(x["event"] for x in read(OUT / "exposed.csv"))
    assignments = {}
    for label in ("A", "B"):
        order = list(sorted(grouped))
        random.Random("review-" + label).shuffle(order)
        keys = {}
        for game, event in order:
            token = hashlib.sha256(
                ("20261223:" + label + ":" + game + ":" + event).encode()
            ).hexdigest()[:20]
            keys[token] = dict(game=game, event=event, prior_example=event in seen)
        if len(keys) != len(order):
            raise ValueError("Duplicate keys")
        assignments[label] = keys
        path = OUT / ("blank-" + label + ".csv")
        if not path.exists():
            with path.open("x", newline="") as f:
                w = csv.writer(f)
                w.writerow(FIELDS)
                w.writerows([[k] + [""] * (len(FIELDS) - 1) for k in keys])
        if read(path) != [dict.fromkeys(FIELDS, "") | {"packet": k} for k in keys]:
            raise ValueError("Existing template changed. Do not overwrite responses.")
    out = OUT / "private-packet-map.json"
    if out.exists():
        if json.loads(out.read_text()) != assignments:
            raise ValueError("Mapping changed")
    else:
        with out.open("x") as f:
            json.dump(assignments, f)
    print(
        len(assignments["A"]),
        "per form;",
        sum(x["prior_example"] for x in assignments["A"].values()),
        "prior examples",
    )


if __name__ == "__main__":
    generate()
