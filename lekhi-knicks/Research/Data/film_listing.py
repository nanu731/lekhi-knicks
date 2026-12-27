"""Check a published listing against a frozen Knicks game. Never start playback."""

import argparse
import csv
from datetime import date
from html.parser import HTMLParser
from http.client import HTTPSConnection, HTTPException
import re
from study000 import SOURCE, read

LIMIT = 1_500_000


class Headings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.tag = None

    def handle_starttag(self, tag, attrs):
        if tag == "meta" and any(
            k == "http-equiv" and (v or "").strip().lower() == "refresh"
            for k, v in attrs
        ):
            raise ValueError("Page refresh blocked")
        if tag in ("h1", "h2", "h3", "h4"):
            self.parts.append([])
            self.tag = tag

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.tag = None

    def handle_data(self, text):
        if self.tag:
            self.parts[-1].append(text)


def words(text):
    return " ".join(re.findall("[a-z0-9]+", text.lower()))


def check(game, url):
    day, away, home = game
    when = date.fromisoformat(day)
    human = when.strftime("%B %d %Y").replace(" 0", " ")
    matchup = words(f"{away} vs {home}")
    schedule = words("NBA Games on TV Today " + when.strftime("%A ") + human)
    replay = words(matchup + " NBA Full Game Replay " + human)
    if url == "https://nbaontv.com/" + schedule.replace(" ", "-"):
        host, kind = "nbaontv.com", "schedule"
    elif re.fullmatch(
        r"https://basketball-video\.com/" + re.escape(replay.replace(" ", "-")) + "-*",
        url,
    ):
        host, kind = "basketball-video.com", "replay listing"
    else:
        raise ValueError("Unrecognized host, path or game date")
    connection = HTTPSConnection(host, timeout=10)
    try:
        connection.request(
            "GET", url[len("https://" + host) :], headers={"Accept": "text/html"}
        )
        res = connection.getresponse()
        if res.status != 200:
            raise ValueError(f"HTTP {res.status}. No redirect or retry")
        if (
            res.getheader("Content-Type", "").split(";")[0].strip().lower()
            != "text/html"
            or res.getheader("Content-Disposition")
            or res.getheader("Refresh")
        ):
            raise ValueError("Unexpected response type or navigation")
        raw = res.read(LIMIT + 1)
    finally:
        connection.close()
    if len(raw) > LIMIT:
        raise ValueError("Oversized page")
    page = Headings()
    page.feed(raw.decode("utf-8", errors="replace"))
    page.close()
    headings = [words(" ".join(parts)) for parts in page.parts]
    if kind == "schedule":
        if schedule in headings and any(
            h == matchup
            or h.endswith(" game of the day " + matchup)
            or h == "game of the day " + matchup
            for h in headings
        ):
            return kind
    elif replay in headings:
        return kind
    raise ValueError("No matching date and matchup in page headings")


def game_info(game_id):
    entry = next(
        (r for r in read(SOURCE / "index.csv") if r["game_id"] == game_id), None
    )
    if not entry:
        raise ValueError("Game outside snapshot")
    with (SOURCE / "games" / (game_id + ".csv")).open(newline="") as f:
        row = next(csv.DictReader(f))
    return (
        entry["date"],
        *(
            row[side + "_team_name"] + " " + row[side + "_team_mascot"]
            for side in ("away", "home")
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_id")
    parser.add_argument("published_url")
    args = parser.parse_args()
    try:
        kind = check(game_info(args.game_id), args.published_url)
    except (ValueError, OSError, HTTPException) as exc:
        parser.exit(1, f"STOP. {exc}\n")
    print(f"Matched {kind} only. Playback and player safety unverified.")
