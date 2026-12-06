#!/usr/bin/env python3
"""Genera los archivos data/*.json que consume la página estática.

Fuentes, todas gratuitas y sin registro:
  - Noticias: Google News RSS (4 consultas).
  - Partidos y tabla: TheSportsDB, clave pública de prueba "123"
    (la tabla llega limitada a los primeros 5 lugares y el ritmo de
    consultas está limitado; por eso cada consulta tiene su propia
    frecuencia y se detiene todo al primer HTTP 429).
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

OUT = "data"
UA = "TuFutFemMX-data/1.0 (+https://github.com/ORDNAV/tufutfem-mx)"
NOW = datetime.now(timezone.utc)
MAX_BYTES = 5 * 1024 * 1024     # tope por respuesta

# Noticias: (consulta, notas que se guardan). La página usa como máximo
# 3 + 4 + 4 + 12 notas nacionales y 3 internacionales.
NEWS_FEEDS = {
    "liga": ("liga mx femenil", 12),
    "seleccion": ("seleccion mexicana femenil", 12),
    "general": ("futbol femenil mexico", 12),
    "internacional": ("futbol femenil internacional", 6),
}
NEWS_MAX_AGE_DAYS = 21
TITLE_MAX = 300

TSDB = "https://www.thesportsdb.com/api/v1/json/123"
LEAGUE_ID = "5206"              # Mexican Liga Femenil
DAYS_BACK, DAYS_AHEAD = 7, 7
KEEP_DAYS = 30                  # días que se conservan partidos ya obtenidos
TSDB_PAUSE = 4.0                # s entre llamadas
TSDB_MAX_CALLS = 8              # tope de llamadas por ejecución
# Antigüedad máxima (horas) antes de repetir cada consulta.
TTL_SEASON, TTL_TABLE, TTL_EDGE = 24, 3, 6
TTL_DAY_NEAR, TTL_DAY_FUTURE, TTL_DAY_PAST = 0, 6, 24

CHANNELS = {
    "own": ("UClydvyNEgLv1cRY8VO6gfmQ", "TuFutFemMX"),
    "liga": ("UCxRPBo4Gtdj_DNhR_BPrC3Q", "Liga MX Femenil"),
}
VIDEOS_PER_CHANNEL = 3          # la página muestra 3 por canal


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("respuesta mayor al tope")
    return data


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def age_hours(stamp):
    """Horas desde `stamp` (ISO UTC); infinito si falta o es inválido."""
    try:
        dt = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return float("inf")
    return (NOW - dt).total_seconds() / 3600


def write(name, obj):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)       # nunca queda un archivo a medias
    print(f"[ok] {path} ({os.path.getsize(path)} bytes)")


def read_prev(name):
    try:
        with open(os.path.join(OUT, name), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def clean(text, limit=TITLE_MAX):
    """Una sola línea, sin caracteres de control, con longitud acotada."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()[:limit]


# ── Noticias ────────────────────────────────────────────────────
def parse_feed(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = clean(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        source = clean(it.findtext("source"), 80)
        try:
            dt = parsedate_to_datetime(it.findtext("pubDate") or "")
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if not title or not link.startswith("https://") or len(link) > 2000:
            continue
        if re.search(r"[\s\"'<>]", link):
            continue
        age = NOW - dt
        if age > timedelta(days=NEWS_MAX_AGE_DAYS) or age < timedelta(hours=-1):
            continue
        # Google News agrega " - Medio" al final del título.
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        if not title or (source and title == "- " + source):
            continue
        items.append({"title": title, "link": link, "pubDate": iso(dt),
                      "source": source})
    items.sort(key=lambda a: a["pubDate"], reverse=True)
    return items


def fetch_feed(query):
    q = urllib.parse.quote_plus(query)
    return parse_feed(get(
        f"https://news.google.com/rss/search?q={q}&hl=es-MX&gl=MX&ceid=MX:es"))


def build_news():
    prev = read_prev("news.json")
    out, seen, ok = {"updatedAt": iso(NOW)}, set(), 0
    for key, (query, limit) in NEWS_FEEDS.items():
        try:
            items = fetch_feed(query)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[warn] noticias '{query}': {e}")
            items = [a for a in prev.get(key, []) if isinstance(a, dict)]
        uniq = []
        for a in items:
            k = a.get("title", "").lower()
            if not k or k in seen:
                continue
            seen.add(k)
            uniq.append(a)
            if len(uniq) >= limit:
                break
        out[key] = uniq
    if ok == 0:
        raise RuntimeError("ningún feed de noticias respondió")
    write("news.json", out)


# ── Partidos y tabla ────────────────────────────────────────────
def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def norm_event(e):
    ts = e.get("strTimestamp") or ""
    if not ts and e.get("dateEvent"):
        ts = f"{e['dateEvent']}T{e.get('strTime') or '00:00:00'}"
    ts = ts.replace(" ", "T")[:19]
    try:
        datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None

    def badge(u):
        u = u or ""
        return u if re.fullmatch(r"https://[\w./-]{1,200}", u) else ""

    return {
        "id": str(e.get("idEvent") or ""),
        "ts": ts + "Z",
        "home": clean(e.get("strHomeTeam"), 60),
        "away": clean(e.get("strAwayTeam"), 60),
        "hs": to_int(e.get("intHomeScore")),
        "as": to_int(e.get("intAwayScore")),
        "status": clean(e.get("strStatus"), 20),
        "round": to_int(e.get("intRound")),
        "venue": clean(e.get("strVenue"), 80),
        "homeBadge": badge(e.get("strHomeTeamBadge")),
        "awayBadge": badge(e.get("strAwayTeamBadge")),
    }


def norm_table(rows):
    table = []
    for r in rows:
        vals = [to_int(r.get(k)) for k in ("intRank", "intPlayed", "intWin", "intDraw",
                                           "intLoss", "intGoalsFor", "intGoalsAgainst",
                                           "intPoints")]
        team = clean(r.get("strTeam"), 60)
        if not team or any(v is None for v in vals):
            continue
        b = r.get("strBadge") or ""
        table.append({"rank": vals[0], "team": team,
                      "badge": b if re.fullmatch(r"https://[\w./-]{1,200}", b) else "",
                      "played": vals[1], "won": vals[2], "drawn": vals[3],
                      "lost": vals[4], "gf": vals[5], "ga": vals[6], "pts": vals[7]})
    return sorted(table, key=lambda r: r["rank"])


def plan_days():
    """Días a consultar: (prioridad, fecha, horas de vigencia)."""
    plan = []
    for d in range(-DAYS_BACK, DAYS_AHEAD + 1):
        day = (NOW + timedelta(days=d)).strftime("%Y-%m-%d")
        ttl = TTL_DAY_NEAR if abs(d) <= 1 else (TTL_DAY_FUTURE if d > 0 else TTL_DAY_PAST)
        plan.append((abs(d), day, ttl))
    return sorted(plan)


def build_scores():
    prev = read_prev("scores.json")
    lo = iso(NOW - timedelta(days=KEEP_DAYS))
    events = {e["id"]: e for e in prev.get("events", [])
              if isinstance(e, dict) and e.get("id") and e.get("ts", "") >= lo}
    season = prev.get("season") or ""
    table = prev.get("table") or []
    fetched = {k: v for k, v in (prev.get("fetched") or {}).items()
               if age_hours(v) < 24 * KEEP_DAYS}
    state = {"ok": 0, "tried": 0, "limited": False}

    def call(key, path, ttl):
        """Consulta `path` si su última lectura tiene más de `ttl` horas."""
        if state["limited"] or state["tried"] >= TSDB_MAX_CALLS:
            return None
        if age_hours(fetched.get(key)) < ttl:
            return None
        if state["tried"]:
            time.sleep(TSDB_PAUSE)
        state["tried"] += 1
        try:
            data = json.loads(get(f"{TSDB}/{path}"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                state["limited"] = True
            print(f"[warn] {path}: HTTP {e.code}")
            return None
        except Exception as e:  # noqa: BLE001
            print(f"[warn] {path}: {e}")
            return None
        if not isinstance(data, dict):
            return None
        state["ok"] += 1
        fetched[key] = iso(NOW)
        return data

    def add(data):
        for e in (data or {}).get("events") or []:
            if not isinstance(e, dict) or str(e.get("idLeague")) != LEAGUE_ID:
                continue
            n = norm_event(e)
            if n and n["id"]:
                events[n["id"]] = n

    # 1) Días cercanos (hoy, ayer, mañana): en cada ejecución.
    days = plan_days()
    for _, day, ttl in days[:3]:
        add(call(f"day:{day}", f"eventsday.php?d={day}&l={LEAGUE_ID}", ttl))

    # 2) Temporada y tabla.
    lg = call("season", f"lookupleague.php?id={LEAGUE_ID}", TTL_SEASON)
    if lg and lg.get("leagues"):
        season = clean(lg["leagues"][0].get("strCurrentSeason"), 20) or season
    if season:
        t = call("table", f"lookuptable.php?l={LEAGUE_ID}&s={urllib.parse.quote(season)}",
                 TTL_TABLE)
        rows = norm_table((t or {}).get("table") or [])
        if rows:
            table = rows

    # 3) Último y próximo partido de la liga (cubre fuera de la ventana de días).
    add(call("past", f"eventspastleague.php?id={LEAGUE_ID}", TTL_EDGE))
    add(call("next", f"eventsnextleague.php?id={LEAGUE_ID}", TTL_EDGE))

    # 4) Resto de la ventana, del día más cercano al más lejano.
    for _, day, ttl in days[3:]:
        add(call(f"day:{day}", f"eventsday.php?d={day}&l={LEAGUE_ID}", ttl))

    if state["tried"] and state["ok"] == 0 and not prev:
        raise RuntimeError("TheSportsDB no respondió y no hay datos previos")
    print(f"[info] TheSportsDB: {state['ok']}/{state['tried']} llamadas correctas"
          + (", detenido por límite de uso" if state["limited"] else ""))
    write("scores.json", {
        "updatedAt": iso(NOW) if state["ok"] else prev.get("updatedAt", iso(NOW)),
        "source": "TheSportsDB",
        "season": season,
        "events": sorted(events.values(), key=lambda x: (x["ts"], x["id"])),
        "table": table,
        "fetched": fetched,
    })


# ── Videos ──────────────────────────────────────────────────────
NS = {"a": "http://www.w3.org/2005/Atom",
      "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}


def parse_channel(xml_bytes, name):
    root = ET.fromstring(xml_bytes)
    vids = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", "", NS)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or ""):
            continue
        stats = e.find("m:group/m:community/m:statistics", NS)
        views = stats.get("views") if stats is not None else None
        vids.append({
            "videoId": vid,
            "title": clean(e.findtext("a:title", "", NS)),
            "publishedAt": clean(e.findtext("a:published", "", NS), 40),
            "views": int(views) if views and views.isdigit() else None,
            "channel": name,
        })
    return vids[:VIDEOS_PER_CHANNEL]


def build_videos():
    prev = read_prev("videos.json")
    out, ok = {"updatedAt": iso(NOW)}, 0
    for key, (cid, name) in CHANNELS.items():
        try:
            out[key] = parse_channel(
                get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"), name)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[warn] videos {name}: {e}")
            out[key] = prev.get(key, [])
    if ok == 0:
        raise RuntimeError("ningún feed de YouTube respondió")
    write("videos.json", out)


def main():
    for step in (build_news, build_videos, build_scores):
        try:
            step()
        except Exception as e:  # noqa: BLE001
            print(f"[error] {step.__name__}: {e} (se conserva el archivo previo)")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUT = sys.argv[1]
    main()
