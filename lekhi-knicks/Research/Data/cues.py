"""Build a local cue sheet without outcomes. Match only verified playback anchors."""

import csv
from study000 import OUT, read
from screens import VIDEOS


def cue(row, anchors):
    game, event = row["game"], row["event"]
    url = "https://www.youtube.com/watch?v=" + VIDEOS[game]
    key = (game, event)
    if key not in anchors:
        return url, "unlocated"
    t = int(anchors[key])
    if t < 0:
        raise ValueError("Negative video time")
    return url + "&t=" + str(max(0, t - 8)) + "s", "manual anchor"


def main():
    items = read(OUT / "film_queue.csv")
    keys = {(r["game"], r["event"]) for r in items}
    anchors = {}
    path = OUT / "anchors.csv"
    if path.exists():
        for row in read(path):
            key = (row["game"], row["event"])
            if key not in keys or key in anchors:
                raise ValueError("Unknown or duplicate anchor")
            anchors[key] = row["video_seconds"]
    lines = [
        [r["game"], r["period"], r["clock"], r["event"], *cue(r, anchors)]
        for r in items
    ]
    with (OUT / "cues.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["game", "period", "clock", "event", "url", "status"])
        w.writerows(lines)
    print("Manual anchors", len(anchors), "of", len(items))


if __name__ == "__main__":
    main()
