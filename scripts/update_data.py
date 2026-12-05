#!/usr/bin/env python3
"""Genera los archivos data/*.json que consume la página estática.

Fuentes, todas gratuitas y sin registro:
  - Noticias: Google News RSS (4 consultas).
  - Partidos y tabla: TheSportsDB, clave pública de prueba "123"
    (la tabla llega limitada a los primeros 5 lugares).
  - Videos: feeds RSS públicos de YouTube por canal.

Solo biblioteca estándar. Si una fuente falla se conserva el archivo
anterior de esa fuente y el script termina con código 0.

Uso: python3 scripts/update_data.py [directorio_de_salida]
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

OUT = sys.argv[1] if len(sys.argv) > 1 else "data"
UA = "TuFutFemMX-data/1.0 (+https://github.com/ORDNAV/tufutfem-mx)"
NOW = datetime.now(timezone.utc)

NEWS_FEEDS = {
    "liga": "liga mx femenil",
    "seleccion": "seleccion mexicana femenil",
    "general": "futbol femenil mexico",
    "internacional": "futbol femenil internacional",
}
NEWS_PER_FEED = 20
NEWS_MAX_AGE_DAYS = 21

TSDB = "https://www.thesportsdb.com/api/v1/json/123"
LEAGUE_ID = "5206"          # Mexican Liga Femenil
DAYS_BACK, DAYS_AHEAD = 7, 7
KEEP_DAYS = 30              # días que se conservan partidos ya obtenidos
TSDB_PAUSE = 4.0            # s entre llamadas (la clave gratuita limita el ritmo)

CHANNELS = {
    "own": ("UClydvyNEgLv1cRY8VO6gfmQ", "TuFutFemMX"),
    "liga": ("UCxRPBo4Gtdj_DNhR_BPrC3Q", "Liga MX Femenil"),
}


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(name, obj):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    print(f"[ok] {path} ({os.path.getsize(path)} bytes)")


# ── Noticias ────────────────────────────────────────────────────
def fetch_feed(query):
    q = urllib.parse.quote_plus(query)
    url = f"https://news.google.com/rss/search?q={q}&hl=es-MX&gl=MX&ceid=MX:es"
    root = ET.fromstring(get(url))
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        source = (it.findtext("source") or "").strip()
        try:
            dt = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if not title or not link.startswith("https://"):
            continue
        if NOW - dt > timedelta(days=NEWS_MAX_AGE_DAYS):
            continue
        # Google News agrega " - Medio" al final del título.
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        items.append({"title": title, "link": link, "pubDate": iso(dt),
                      "source": source})
    items.sort(key=lambda a: a["pubDate"], reverse=True)
    return items


def build_news():
    out, seen, ok = {"updatedAt": iso(NOW)}, set(), 0
    for key, query in NEWS_FEEDS.items():
        try:
            items = fetch_feed(query)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[warn] noticias '{query}': {e}")
            items = []
        uniq = []
        for a in items:
            k = a["title"].lower()
            if k in seen:
                continue
            seen.add(k)
            uniq.append(a)
            if len(uniq) >= NEWS_PER_FEED:
                break
        out[key] = uniq
    if ok == 0:
        raise RuntimeError("ningún feed de noticias respondió")
    write("news.json", out)


# ── Partidos y tabla ────────────────────────────────────────────
def tsdb(path):
    data = json.loads(get(f"{TSDB}/{path}"))
    time.sleep(TSDB_PAUSE)
    return data


def norm_event(e):
    ts = e.get("strTimestamp") or ""
    if not ts and e.get("dateEvent"):
        ts = f"{e['dateEvent']}T{e.get('strTime') or '00:00:00'}"
    ts = ts.replace(" ", "T")[:19]
    if len(ts) < 19:
        return None

    def num(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    return {
        "id": e.get("idEvent"),
        "ts": ts + "Z",
        "home": e.get("strHomeTeam") or "",
        "away": e.get("strAwayTeam") or "",
        "hs": num(e.get("intHomeScore")),
        "as": num(e.get("intAwayScore")),
        "status": e.get("strStatus") or "",
        "round": num(e.get("intRound")),
        "venue": e.get("strVenue") or "",
        "homeBadge": e.get("strHomeTeamBadge") or "",
        "awayBadge": e.get("strAwayTeamBadge") or "",
    }


def build_scores():
    path = os.path.join(OUT, "scores.json")
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except (OSError, ValueError):
        prev = {}

    lo = iso(NOW - timedelta(days=KEEP_DAYS))
    events = {e["id"]: e for e in prev.get("events", []) if e.get("ts", "") >= lo}
    season, table = prev.get("season", ""), prev.get("table", [])
    state = {"ok": 0, "limited": False}

    def call(p):
        """Una llamada; tras el primer 429 ya no se hacen más."""
        if state["limited"]:
            return None
        try:
            data = tsdb(p)
            state["ok"] += 1
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                state["limited"] = True
            print(f"[warn] {p}: HTTP {e.code}")
        except Exception as e:  # noqa: BLE001
            print(f"[warn] {p}: {e}")
        time.sleep(TSDB_PAUSE)
        return None

    def add(data):
        for e in (data or {}).get("events") or []:
            if str(e.get("idLeague")) != LEAGUE_ID:
                continue
            n = norm_event(e)
            if n and n["id"]:
                events[n["id"]] = n

    # 1) Tabla. 2) Último y próximo partido. 3) Días, del más cercano al más lejano.
    lg = call(f"lookupleague.php?id={LEAGUE_ID}")
    if lg and lg.get("leagues"):
        season = lg["leagues"][0].get("strCurrentSeason") or season
    if season:
        t = call(f"lookuptable.php?l={LEAGUE_ID}&s={urllib.parse.quote(season)}")
        rows = (t or {}).get("table") or []
        if rows:
            table = [{
                "rank": int(r["intRank"]), "team": r["strTeam"],
                "badge": r.get("strBadge") or "",
                "played": int(r["intPlayed"]), "won": int(r["intWin"]),
                "drawn": int(r["intDraw"]), "lost": int(r["intLoss"]),
                "gf": int(r["intGoalsFor"]), "ga": int(r["intGoalsAgainst"]),
                "pts": int(r["intPoints"]),
            } for r in rows]
    add(call(f"eventspastleague.php?id={LEAGUE_ID}"))
    add(call(f"eventsnextleague.php?id={LEAGUE_ID}"))
    offsets = [0]
    for d in range(1, max(DAYS_BACK, DAYS_AHEAD) + 1):
        if d <= DAYS_AHEAD:
            offsets.append(d)
        if d <= DAYS_BACK:
            offsets.append(-d)
    for d in offsets:
        day = (NOW + timedelta(days=d)).strftime("%Y-%m-%d")
        add(call(f"eventsday.php?d={day}&l={LEAGUE_ID}"))

    if state["ok"] == 0:
        raise RuntimeError("TheSportsDB no respondió")
    print(f"[info] TheSportsDB: {state['ok']} llamadas correctas"
          + (", detenido por límite de uso" if state["limited"] else ""))
    write("scores.json", {
        "updatedAt": iso(NOW),
        "source": "TheSportsDB",
        "season": season,
        "events": sorted(events.values(), key=lambda x: x["ts"]),
        "table": table,
    })


# ── Videos ──────────────────────────────────────────────────────
NS = {"a": "http://www.w3.org/2005/Atom",
      "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}


def fetch_channel(cid, name):
    root = ET.fromstring(
        get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"))
    vids = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", "", NS)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or ""):
            continue
        stats = e.find("m:group/m:community/m:statistics", NS)
        views = stats.get("views") if stats is not None else None
        vids.append({
            "videoId": vid,
            "title": (e.findtext("a:title", "", NS) or "").strip(),
            "publishedAt": e.findtext("a:published", "", NS),
            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "views": int(views) if views and views.isdigit() else None,
            "channel": name,
        })
    return vids[:9]


def build_videos():
    out, ok = {"updatedAt": iso(NOW)}, 0
    for key, (cid, name) in CHANNELS.items():
        try:
            out[key] = fetch_channel(cid, name)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[warn] videos {name}: {e}")
            out[key] = []
    if ok == 0:
        raise RuntimeError("ningún feed de YouTube respondió")
    write("videos.json", out)


if __name__ == "__main__":
    for step in (build_news, build_videos, build_scores):
        try:
            step()
        except Exception as e:  # noqa: BLE001
            print(f"[error] {step.__name__}: {e} (se conserva el archivo previo)")
