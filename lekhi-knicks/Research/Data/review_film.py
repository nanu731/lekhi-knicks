"""Time a masked Study 000 review with authorized playback in a separate viewer."""

import argparse
import json
import time
from collections import Counter
from study000 import OUT, read


def record(item, reviewer, ask=input, clock=time.monotonic):
    print(item["game"], "Q" + item["period"], item["clock"], "event", item["event"])
    ask("Pause before the outcome. Press Enter to begin timing lookup and review. ")
    start = clock()
    result = dict(item, reviewer=reviewer)
    for key, options in [
        ("access", ("yes", "no", "unknown")),
        ("lead_in", ("visible", "obstructed", "unknown")),
        ("masked", ("yes", "no", "unknown")),
    ]:
        answer = ""
        while answer not in options:
            answer = ask(key + " (" + "/".join(options) + ") ").strip().lower()
        result[key] = answer
        if answer != options[0]:
            break
    if result.get("access") == "yes":
        result["reference"] = ask("Local film reference without credentials: ").strip()
    if result.get("masked") == "yes":
        for key in ("cue", "action", "alternative", "uncertainty"):
            result[key] = ask(key + " (blank if unknown) ").strip() or "unknown"
    result["seconds"] = round(clock() - start, 2)
    return result


def summary(items, reviews):
    for game in sorted({item["game"] for item in items}):
        subset = [item for item in items if item["game"] == game]
        found = [reviews[i["event"]] for i in subset if i["event"] in reviews]
        print(game, "references", len(subset), "unreviewed", len(subset) - len(found))
        for key in ("access", "lead_in", "masked"):
            print(key, dict(Counter(r.get(key, "unrated") for r in found)))
        print(
            "masked review seconds",
            [r["seconds"] for r in found if r.get("masked") == "yes"],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviewer", choices=("A", "B"))
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    items = read(OUT / "film_queue.csv")
    if len(items) != 20 or len({i["event"] for i in items}) != 20:
        raise ValueError("Expected 20 unique review events")
    reviews = {}
    for item in items:
        event = item["event"]
        if not event.isdecimal():
            raise ValueError("Invalid or duplicate event")
        path = OUT / ("review-" + args.reviewer + "-" + event + ".json")
        if path.exists():
            row = json.loads(path.read_text())
            if (
                any(row[k] != v for k, v in item.items())
                or row["reviewer"] != args.reviewer
            ):
                raise ValueError("Review does not match queue")
            reviews[event] = row
        elif not args.summary:
            row = record(item, args.reviewer)
            with path.open("x") as f:
                json.dump(row, f, indent=2)
            reviews[event] = row
            if input("Enter to continue, q to pause: ").strip().lower() == "q":
                break
    summary(items, reviews)


if __name__ == "__main__":
    main()
