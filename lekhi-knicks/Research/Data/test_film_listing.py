import unittest
from unittest.mock import patch
from film_listing import check

GAME = ("2026-12-01", "New York Knicks", "Chicago Bulls")
DAY = "https://nbaontv.com/nba-games-on-tv-today-tuesday-december-1-2026"
REPLAY = "https://basketball-video.com/new-york-knicks-vs-chicago-bulls-nba-full-game-replay-december-1-2026-"
PAGE = b"<h1>NBA Games on TV Today - Tuesday, December 1, 2026</h1><h2>New York Knicks vs. Chicago Bulls</h2>"


class ListingTests(unittest.TestCase):
    def test_bad_destination_never_requested(self):
        with patch("film_listing.HTTPSConnection") as conn:
            for bad in (
                "http://nbaontv.com/",
                "https://nbaontv.com.evil.example/",
                "https://nbaontv.com@elsewhere.example/",
                "https://nbaontv.com:444/",
                "https://nbaontv.com//",
                "https://nbaontv.com/../",
                "https://nbaontv.com/\\",
            ):
                with self.assertRaises(ValueError):
                    check(GAME, bad + DAY.split(".com/")[1])
            for bad in (
                DAY + "?next=ad",
                DAY + "#watch",
                DAY.replace("1-2026", "2-2026"),
                REPLAY.replace("bulls", "nets"),
            ):
                with self.assertRaises(ValueError):
                    check(GAME, bad)
            conn.assert_not_called()

    def test_only_one_request(self):
        with patch("film_listing.HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = lambda k, d="": {
                "Content-Type": "text/html"
            }.get(k, d)
            response.read.return_value = (
                PAGE
                + b'<iframe src="https://ads.example"></iframe><script>open("fake")</script>'
            )
            self.assertEqual(check(GAME, DAY), "schedule")
            conn.return_value.request.assert_called_once()
            response.read.return_value = b"<h1>New York Knicks vs Chicago Bulls - NBA - Full Game Replay - December 1, 2026</h1>"
            self.assertEqual(check(GAME, REPLAY), "replay listing")

    def test_block_redirect_denial_and_unrelated_content(self):
        with patch("film_listing.HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            for status in (302, 403, 429):
                response.status = status
                with self.assertRaises(ValueError):
                    check(GAME, DAY)
            response.read.assert_not_called()
            response.status = 200
            response.getheader.side_effect = lambda k, d="": {
                "Content-Type": "text/html"
            }.get(k, d)
            for html in (
                PAGE.replace(b"Bulls", b"Nets"),
                PAGE.replace(b"2026", b"2025"),
                b"<script>" + PAGE + b"</script>",
                b'<meta http-equiv="refresh">' + PAGE,
            ):
                response.read.return_value = html
                with self.assertRaises(ValueError):
                    check(GAME, DAY)

    def test_refuse_downloads_and_refresh_headers(self):
        with patch("film_listing.HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            for override in (
                {"Content-Disposition": "attachment"},
                {"Refresh": "0;url=ad"},
                {"Content-Type": "application/octet-stream"},
            ):
                headers = {"Content-Type": "text/html", **override}
                response.getheader.side_effect = headers.get
                with self.assertRaises(ValueError):
                    check(GAME, DAY)
            response.read.assert_not_called()
