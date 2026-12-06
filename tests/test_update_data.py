"""Pruebas de lógica y de carga de scripts/update_data.py. Sin red.

Ejecutar: python3 -m unittest discover -s tests -v
"""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import update_data as U  # noqa: E402

FIXED_NOW = datetime(2026, 12, 5, 18, 0, 0, tzinfo=timezone.utc)


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{l}</link><pubDate>{d}</pubDate>"
        f"<source url='https://x.mx'>{s}</source></item>" for t, l, d, s in items)
    return f"<?xml version='1.0'?><rss><channel>{body}</channel></rss>".encode()


def rfc(dt):
    return dt.strftime("%a, %d %b %Y %H:%M:%S GMT")


def ev(i, ts, home="A Femenil", away="B Femenil", hs=None, as_=None, status="NS",
       league="5206"):
    return {"idEvent": str(i), "idLeague": league, "strTimestamp": ts,
            "strHomeTeam": home, "strAwayTeam": away, "intHomeScore": hs,
            "intAwayScore": as_, "strStatus": status, "intRound": "3",
            "strHomeTeamBadge": "https://r2.thesportsdb.com/images/a.png",
            "strAwayTeamBadge": "javascript:alert(1)"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._saved = (U.OUT, U.NOW, U.get, U.time.sleep)
        U.OUT, U.NOW = self.tmp.name, FIXED_NOW
        U.time.sleep = lambda s: None
        self.calls = []

    def tearDown(self):
        U.OUT, U.NOW, U.get, U.time.sleep = self._saved

    def route(self, fn):
        def fake(url, timeout=25):
            self.calls.append(url)
            return fn(url)
        U.get = fake

    def run_quiet(self, fn):
        buf = io.StringIO()
        with redirect_stdout(buf):
            fn()
        return buf.getvalue()

    def load(self, name):
        with open(os.path.join(self.tmp.name, name), encoding="utf-8") as f:
            return json.load(f)

    def seed(self, name, obj):
        with open(os.path.join(self.tmp.name, name), "w", encoding="utf-8") as f:
            json.dump(obj, f)


class Helpers(Base):
    def test_iso_and_age(self):
        self.assertEqual(U.iso(FIXED_NOW), "2026-12-05T18:00:00Z")
        self.assertAlmostEqual(U.age_hours("2026-12-05T15:00:00Z"), 3.0)
        for bad in (None, "", "ayer", 5, "2026-13-40T00:00:00Z"):
            self.assertEqual(U.age_hours(bad), float("inf"))

    def test_clean(self):
        self.assertEqual(U.clean("  a\n\tb\x00c  "), "a b c")
        self.assertEqual(U.clean(None), "")
        self.assertEqual(len(U.clean("x" * 5000)), U.TITLE_MAX)

    def test_to_int(self):
        self.assertEqual([U.to_int(v) for v in ("3", 0, None, "", "x", "2.5")],
                         [3, 0, None, None, None, None])


class News(Base):
    def test_parse_filters_and_orders(self):
        n = FIXED_NOW
        xml = rss([
            ("Nota vieja - Medio", "https://n.g/1", rfc(n - timedelta(days=40)), "Medio"),
            ("Nota A - Medio", "https://n.g/2", rfc(n - timedelta(hours=5)), "Medio"),
            ("Nota B - Otro", "https://n.g/3", rfc(n - timedelta(hours=1)), "Medio"),
            ("Sin fecha", "https://n.g/4", "no es fecha", "Medio"),
            ("Enlace http", "http://n.g/5", rfc(n), "Medio"),
            ("Enlace js", "javascript:alert(1)", rfc(n), "Medio"),
            ("Con comillas", "https://n.g/6&quot;onclick=&quot;x", rfc(n), "Medio"),
            ("Del futuro", "https://n.g/7", rfc(n + timedelta(days=2)), "Medio"),
            ("", "https://n.g/8", rfc(n), "Medio"),
            (" - Medio", "https://n.g/9", rfc(n), "Medio"),
        ])
        items = U.parse_feed(xml)
        self.assertEqual([a["title"] for a in items], ["Nota B - Otro", "Nota A"])
        self.assertEqual(items[1]["source"], "Medio")
        self.assertEqual(items[0]["pubDate"], "2026-12-05T17:00:00Z")

    def test_markup_in_title_is_kept_as_text(self):
        xml = rss([("&lt;script&gt;alert(1)&lt;/script&gt;", "https://n.g/1",
                    rfc(FIXED_NOW), "M")])
        self.assertEqual(U.parse_feed(xml)[0]["title"], "<script>alert(1)</script>")

    def test_build_dedupes_across_feeds_and_limits(self):
        n = FIXED_NOW
        many = [(f"Nota {i}", f"https://n.g/{i}", rfc(n - timedelta(minutes=i)), "M")
                for i in range(50)]
        self.route(lambda url: rss(many))
        self.run_quiet(U.build_news)
        d = self.load("news.json")
        self.assertEqual(len(d["liga"]), 12)
        self.assertEqual(len(d["seleccion"]), 12)
        self.assertEqual(len(d["internacional"]), 6)
        titles = [a["title"] for k in U.NEWS_FEEDS for a in d[k]]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(len(self.calls), 4)

    def test_one_feed_down_keeps_previous_section(self):
        self.seed("news.json", {"liga": [{"title": "Previa", "link": "https://n.g/p",
                                          "pubDate": "2026-12-05T10:00:00Z", "source": "M"}]})

        def fn(url):
            if "liga+mx" in url:
                raise urllib.error.URLError("caída")
            return rss([("Otra", "https://n.g/o", rfc(FIXED_NOW), "M")])
        self.route(fn)
        self.run_quiet(U.build_news)
        d = self.load("news.json")
        self.assertEqual(d["liga"][0]["title"], "Previa")
        self.assertEqual(d["seleccion"][0]["title"], "Otra")

    def test_all_feeds_down_keeps_file(self):
        self.seed("news.json", {"marca": 1})

        def fn(url):
            raise urllib.error.URLError("caída")
        self.route(fn)
        out = self.run_quiet(U.main)
        self.assertIn("[error] build_news", out)
        self.assertEqual(self.load("news.json"), {"marca": 1})

    def test_malformed_xml(self):
        self.seed("news.json", {"marca": 1})
        self.route(lambda url: b"<rss><channel><item>")
        self.run_quiet(U.main)
        self.assertEqual(self.load("news.json"), {"marca": 1})


class Scores(Base):
    def api(self, days=None, table=None, limit_after=None, fail=()):
        days = days or {}

        def fn(url):
            if limit_after is not None and len(self.calls) > limit_after:
                raise urllib.error.HTTPError(url, 429, "Too Many", {}, None)
            for f in fail:
                if f in url:
                    raise urllib.error.URLError("caída")
            if "lookupleague" in url:
                return json.dumps({"leagues": [{"strCurrentSeason": "2026-2027"}]}).encode()
            if "lookuptable" in url:
                return json.dumps({"table": table or []}).encode()
            if "eventsday" in url:
                d = url.split("d=")[1][:10]
                return json.dumps({"events": days.get(d)}).encode()
            return json.dumps({"events": None}).encode()
        self.route(fn)

    def test_norm_event(self):
        e = U.norm_event(ev(1, "2026-12-09T21:00:00", hs="2", as_="0", status="FT"))
        self.assertEqual((e["ts"], e["hs"], e["as"], e["round"]),
                         ("2026-12-09T21:00:00Z", 2, 0, 3))
        self.assertEqual(e["awayBadge"], "")            # esquema no https
        self.assertTrue(e["homeBadge"].startswith("https://"))
        self.assertIsNone(U.norm_event({"idEvent": "1", "strTimestamp": "basura"}))
        self.assertIsNone(U.norm_event({"idEvent": "1"}))
        alt = U.norm_event({"idEvent": "2", "dateEvent": "2026-12-09", "strTime": "21:00:00"})
        self.assertEqual(alt["ts"], "2026-12-09T21:00:00Z")

    def test_norm_table_skips_bad_rows(self):
        good = {"intRank": "2", "strTeam": "B", "intPlayed": "1", "intWin": "1",
                "intDraw": "0", "intLoss": "0", "intGoalsFor": "3",
                "intGoalsAgainst": "1", "intPoints": "3"}
        first = dict(good, intRank="1", strTeam="A")
        bad = dict(good, intPoints="<img>")
        t = U.norm_table([good, bad, first, {}])
        self.assertEqual([r["team"] for r in t], ["A", "B"])
        self.assertTrue(all(isinstance(r["pts"], int) for r in t))

    def test_first_run_is_capped_and_prioritised(self):
        self.api(days={"2026-12-05": [ev(1, "2026-12-05T21:00:00")]})
        self.run_quiet(U.build_scores)
        self.assertEqual(len(self.calls), U.TSDB_MAX_CALLS)
        # Las tres primeras son ayer, hoy y mañana.
        first = sorted(u.split("d=")[1][:10] for u in self.calls[:3])
        self.assertEqual(first, ["2026-12-04", "2026-12-05", "2026-12-06"])
        d = self.load("scores.json")
        self.assertEqual(d["season"], "2026-2027")
        self.assertEqual([e["id"] for e in d["events"]], ["1"])

    def test_steady_state_makes_three_calls(self):
        self.api()
        for _ in range(4):                      # llena la ventana completa
            self.calls.clear()
            self.run_quiet(U.build_scores)
        self.calls.clear()
        self.run_quiet(U.build_scores)
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all("eventsday" in u for u in self.calls))

    def test_ttl_expiry_refetches_table(self):
        self.api()
        for _ in range(4):
            self.run_quiet(U.build_scores)
        U.NOW = FIXED_NOW + timedelta(hours=3, minutes=1)
        self.calls.clear()
        self.run_quiet(U.build_scores)
        self.assertEqual(sum("lookuptable" in u for u in self.calls), 1)

    def test_stops_at_429_and_keeps_previous(self):
        self.seed("scores.json", {
            "updatedAt": "2026-12-05T17:00:00Z", "season": "2026-2027",
            "events": [{"id": "9", "ts": "2026-12-01T03:00:00Z", "home": "X", "away": "Y",
                        "hs": 1, "as": 0, "status": "FT"},
                       {"id": "8", "ts": "2026-10-01T03:00:00Z", "home": "V", "away": "W"}],
            "table": [{"rank": 1, "team": "X"}], "fetched": {}})
        self.api(limit_after=1)
        out = self.run_quiet(U.build_scores)
        self.assertIn("límite de uso", out)
        self.assertEqual(len(self.calls), 2)    # una correcta y la que recibió 429
        d = self.load("scores.json")
        self.assertEqual([e["id"] for e in d["events"]], ["9"])   # el de octubre caduca
        self.assertEqual(d["table"], [{"rank": 1, "team": "X"}])

    def test_total_outage_keeps_timestamp(self):
        self.seed("scores.json", {"updatedAt": "2026-12-05T17:00:00Z", "events": [],
                                  "table": [], "season": "s", "fetched": {}})
        self.api(limit_after=0)
        self.run_quiet(U.build_scores)
        self.assertEqual(self.load("scores.json")["updatedAt"], "2026-12-05T17:00:00Z")

    def test_outage_without_previous_writes_nothing(self):
        self.api(limit_after=0)
        out = self.run_quiet(U.main)
        self.assertIn("[error] build_scores", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "scores.json")))

    def test_update_overwrites_same_event_and_ignores_other_leagues(self):
        self.api(days={"2026-12-05": [ev(1, "2026-12-05T21:00:00")]})
        self.run_quiet(U.build_scores)
        self.api(days={"2026-12-05": [ev(1, "2026-12-05T21:00:00", hs="2", as_="1",
                                         status="FT"),
                                      ev(2, "2026-12-05T21:00:00", league="4350")]})
        self.run_quiet(U.build_scores)
        d = self.load("scores.json")
        self.assertEqual(len(d["events"]), 1)
        self.assertEqual((d["events"][0]["hs"], d["events"][0]["status"]), (2, "FT"))

    def test_corrupt_previous_file(self):
        with open(os.path.join(self.tmp.name, "scores.json"), "w") as f:
            f.write("{no es json")
        self.api()
        self.run_quiet(U.build_scores)
        self.assertEqual(self.load("scores.json")["events"], [])

    def test_garbage_shapes_do_not_crash(self):
        def fn(url):
            if "eventsday" in url:
                return json.dumps({"events": [None, 5, "x", {}, {"idLeague": "5206"}]}).encode()
            return b"[]"
        self.route(fn)
        self.run_quiet(U.build_scores)
        self.assertEqual(self.load("scores.json")["events"], [])


class Videos(Base):
    FEED = (b"<feed xmlns='http://www.w3.org/2005/Atom' "
            b"xmlns:yt='http://www.youtube.com/xml/schemas/2015' "
            b"xmlns:media='http://search.yahoo.com/mrss/'>%s</feed>")

    def entry(self, vid, views="10"):
        return (f"<entry><yt:videoId>{vid}</yt:videoId><title>T {vid}</title>"
                f"<published>2026-12-02T04:50:03+00:00</published><media:group>"
                f"<media:community><media:statistics views='{views}'/></media:community>"
                f"</media:group></entry>").encode()

    def test_parse_channel(self):
        xml = self.FEED % b"".join([self.entry("abcdefghijk"), self.entry("corto"),
                                    self.entry("&quot;&gt;&lt;img src=x"), self.entry("ABCDEFGHIJ_", "x"),
                                    self.entry("0123456789-"), self.entry("zzzzzzzzzzz")])
        v = U.parse_channel(xml, "Canal")
        self.assertEqual([x["videoId"] for x in v],
                         ["abcdefghijk", "ABCDEFGHIJ_", "0123456789-"])
        self.assertEqual((v[0]["views"], v[1]["views"]), (10, None))

    def test_one_channel_down(self):
        self.seed("videos.json", {"own": [{"videoId": "abcdefghijk"}], "liga": []})

        def fn(url):
            if U.CHANNELS["own"][0] in url:
                raise urllib.error.URLError("caída")
            return self.FEED % self.entry("abcdefghijk")
        self.route(fn)
        self.run_quiet(U.build_videos)
        d = self.load("videos.json")
        self.assertEqual(d["own"], [{"videoId": "abcdefghijk"}])
        self.assertEqual(len(d["liga"]), 1)


class Stress(Base):
    def test_large_inputs(self):
        n = FIXED_NOW
        big = rss([(f"Nota {i} " + "ñ" * 400, f"https://n.g/{i}",
                    rfc(n - timedelta(seconds=i)), "Medio") for i in range(20000)])
        t0 = time.perf_counter()
        items = U.parse_feed(big)
        dt_news = time.perf_counter() - t0
        self.assertEqual(len(items), 20000)
        self.assertTrue(all(len(a["title"]) <= U.TITLE_MAX for a in items))

        day = [ev(i, "2026-12-05T21:00:00") for i in range(5000)]
        self.route(lambda url: json.dumps({"events": day}).encode()
                   if "eventsday" in url else b"{}")
        t0 = time.perf_counter()
        self.run_quiet(U.build_scores)
        dt_scores = time.perf_counter() - t0
        self.assertEqual(len(self.load("scores.json")["events"]), 5000)
        print(f"\n    20 000 notas: {dt_news:.2f} s · 5 000 partidos x 3 días: {dt_scores:.2f} s")
        self.assertLess(dt_news, 20)
        self.assertLess(dt_scores, 20)

    def test_oversized_response_is_rejected(self):
        class R:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b"x" * n
        U.get = self._saved[2]
        orig = U.urllib.request.urlopen
        U.urllib.request.urlopen = lambda req, timeout=0: R()
        try:
            with self.assertRaises(ValueError):
                U.get("https://example.invalid/")
        finally:
            U.urllib.request.urlopen = orig


if __name__ == "__main__":
    unittest.main(verbosity=2)
