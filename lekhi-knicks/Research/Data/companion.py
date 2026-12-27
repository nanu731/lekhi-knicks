"""Build the offline clock companion. Keep all data and observations local."""

from pathlib import Path
import json
from study000 import LOCAL, OUT, SOURCE, read, seconds, verify
from film_pairs import candidates


def start_time(q, target, opening):
    cap = 720 if q <= 4 else 300
    if q < 1 or not 0 <= target <= cap:
        raise ValueError("Invalid quarter clock")
    if opening is None:
        return min(cap, target + 18)
    if not target <= opening <= cap:
        raise ValueError("Invalid opening clock")
    return min(cap, max(opening + 5, target + 8))


def sessions(rows):
    plays = {}
    for row in rows:
        q, t = int(row["period"]), seconds(row["clock"])
        g, e = row["game"], row["event"]
        s = row["study"]
        play = plays.setdefault((g, e), dict(game=g, id=e, q=q, t=t, studies={}))
        if (play["q"], play["t"]) != (q, t) or s in play["studies"]:
            raise ValueError("Inconsistent event or duplicate study")
        start = seconds(row["start"]) if row["start"] else None
        play["studies"][s] = dict(
            start=start_time(q, t, start),
            selected=row["selected"] == "True",
            label=row["group"],
            between=int(row["between"]),
        )
    return list(plays.values())


def main():
    verify()
    games = {}
    reviews = OUT / "film_access.json"
    access = json.loads(reviews.read_text())["games"] if reviews.exists() else {}
    pool = read(OUT / "contrast_queue.csv")
    plays = sessions(pool)
    for r in read(SOURCE / "index.csv"):
        g = r["game_id"]
        if r["date"] > "2026-12-23":
            raise ValueError("Holdout")
        checked = access.get(g, {})
        games[g] = dict(
            title=f"{r['date']} · {r['away']} at {r['home']}",
            listed=len(checked.get("paths", [])) == 1,
            verified=bool(checked.get("listing") and checked.get("schedule")),
        )
        actual = [x for x in pool if x["game"] == g]
        fields = "study event period clock start between group".split()
        expected = list(candidates(read(SOURCE / "games" / f"{g}.csv")))
        if [[x[k] for k in fields] for x in actual] != [
            [str(x[k]) for k in fields] for x in expected
        ]:
            raise ValueError("Regenerate the contrast queue for " + g)
    if not plays or any(x["game"] not in games for x in plays):
        raise ValueError("Missing or out-of-scope plays")
    data = json.dumps(dict(games=games, plays=plays), separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    page = Path(__file__).with_name("companion.html").read_text()
    dest = LOCAL / "Reports" / "Companion.html"
    temp = dest.with_suffix(".tmp")
    temp.write_text(page.replace("/*QUEUE*/null", data))
    temp.replace(dest)
    print(
        len(games),
        "games",
        len(plays),
        "plays",
        sum(any(a["selected"] for a in x["studies"].values()) for x in plays),
        "shortlist",
    )


if __name__ == "__main__":
    main()
