'use strict';
/**
 * GET /api/scores          — live/today's Liga MX Femenil fixtures
 * GET /api/scores/leagues  — discovery endpoint: find your league ID once
 *
 * Requires:
 *   API_FOOTBALL_KEY       — free registration at api-football.com
 *   LIGAMX_FEM_LEAGUE_ID   — found via /api/scores/leagues
 */

const API_KEY    = process.env.API_FOOTBALL_KEY        || '';
const LEAGUE_ID  = process.env.LIGAMX_FEM_LEAGUE_ID    || '';
const CACHE_LIVE = parseInt(process.env.CACHE_TTL_SCORES || '60000',   10); // 60s live
const CACHE_IDLE = 5 * 60 * 1000;                                          // 5min when no game

const BASE_URL   = 'https://v3.football.api-sports.io';

const cache = { data: null, ts: 0 };

function apiHeaders() {
  return {
    'x-apisports-key': API_KEY,
    'Accept': 'application/json',
    'User-Agent': 'TuFutFemMX/1.0'
  };
}

function isMatchDay(fixtures) {
  return fixtures.some(f => ['1H','HT','2H','ET','P'].includes(f.fixture?.status?.short));
}

async function apiFetch(path) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const res = await fetch(`${BASE_URL}${path}`, {
      headers: apiHeaders(),
      signal: controller.signal
    });
    if (!res.ok) throw new Error(`API-Football ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function handleScores(req, res) {
  if (!API_KEY) {
    return res.status(503).json({
      error: 'API-Football no configurado',
      hint: 'Agrega API_FOOTBALL_KEY y LIGAMX_FEM_LEAGUE_ID al archivo .env'
    });
  }

  const now = Date.now();
  const ttl = cache.data && isMatchDay(cache.data) ? CACHE_LIVE : CACHE_IDLE;

  if (cache.data && (now - cache.ts) < ttl) {
    return res
      .set('Cache-Control', `public, max-age=${Math.floor(ttl/1000)}`)
      .set('X-Cache', 'HIT')
      .json(cache.data);
  }

  try {
    const today = new Date().toISOString().slice(0,10);
    const year  = new Date().getFullYear();

    const data = await apiFetch(
      `/fixtures?league=${LEAGUE_ID}&season=${year}&date=${today}&timezone=America/Mexico_City`
    );

    const fixtures = (data.response || []).map(f => ({
      id:        f.fixture?.id,
      status:    f.fixture?.status,
      date:      f.fixture?.date,
      venue:     f.fixture?.venue?.name,
      home:      { name: f.teams?.home?.name, logo: f.teams?.home?.logo, goals: f.goals?.home },
      away:      { name: f.teams?.away?.name, logo: f.teams?.away?.logo, goals: f.goals?.away },
      round:     f.league?.round
    }));

    cache.data = fixtures;
    cache.ts   = now;

    return res
      .set('Cache-Control', `public, max-age=${Math.floor(ttl/1000)}`)
      .set('X-Cache', 'MISS')
      .json(fixtures);

  } catch (err) {
    console.error('[scores] fetch error:', err.message);
    if (cache.data) {
      return res.set('X-Cache','STALE').json(cache.data);
    }
    return res.status(502).json({ error: 'Error obteniendo resultados', detail: err.message });
  }
}

/* ── League discovery endpoint ─────────────────────────────── */
const leagueCache = { data: null, ts: 0 };

export async function handleLeagues(req, res) {
  if (!API_KEY) {
    return res.status(503).json({
      error: 'API_FOOTBALL_KEY no configurado',
      hint: 'Agrega la key al .env y reinicia el servidor'
    });
  }

  const now = Date.now();
  if (leagueCache.data && (now - leagueCache.ts) < 3_600_000) {
    return res.set('X-Cache','HIT').json(leagueCache.data);
  }

  try {
    const data = await apiFetch('/leagues?country=Mexico&type=League');
    const leagues = (data.response || []).map(l => ({
      id:      l.league?.id,
      name:    l.league?.name,
      country: l.country?.name,
      season:  l.seasons?.slice(-1)[0]?.year
    }));

    leagueCache.data = leagues;
    leagueCache.ts   = now;

    return res
      .set('Cache-Control', 'public, max-age=3600')
      .json(leagues);
  } catch (err) {
    return res.status(502).json({ error: err.message });
  }
}
