'use strict';
/**
 * GET /api/standings
 * Scrapes Liga MX Femenil standings from FBref.com.
 * No API key needed. Cached 4 hours (runs once per matchday is enough).
 *
 * FBref Liga MX Femenil URL:
 * https://fbref.com/en/comps/30/Liga-MX-Femenil-Stats
 */

const CACHE_TTL = 4 * 60 * 60 * 1000; // 4 hours
const FBREF_URL = 'https://fbref.com/en/comps/30/Liga-MX-Femenil-Stats';

const cache = { data: null, ts: 0 };

/**
 * Minimal HTML table parser — no external deps (no cheerio needed).
 * Extracts the first <table> it finds that contains "Pld" or "MP" header.
 */
function parseStandings(html) {
  // Find standings table
  const tableMatch = html.match(/<table[^>]*id="[^"]*standings[^"]*"[^>]*>([\s\S]*?)<\/table>/i)
                  || html.match(/<table[^>]*>([\s\S]*?Pts[\s\S]*?)<\/table>/i);

  if (!tableMatch) return [];

  const table = tableMatch[0];

  // Extract headers
  const headers = [];
  const thRegex = /<th[^>]*data-stat="([^"]*)"[^>]*>([\s\S]*?)<\/th>/g;
  let thMatch;
  while ((thMatch = thRegex.exec(table)) !== null) {
    headers.push(thMatch[1]);
  }

  // Extract rows
  const rows    = [];
  const trRegex = /<tr[^>]*>([\s\S]*?)<\/tr>/g;
  let   trMatch;

  while ((trMatch = trRegex.exec(table)) !== null) {
    const row  = trMatch[1];
    const cells = {};
    const tdRx  = /<t[dh][^>]*data-stat="([^"]*)"[^>]*>([\s\S]*?)<\/t[dh]>/g;
    let   tdM;
    while ((tdM = tdRx.exec(row)) !== null) {
      const stat = tdM[1];
      const val  = tdM[2].replace(/<[^>]+>/g,'').trim();
      cells[stat] = val;
    }
    if (cells.team || cells.squad) {
      rows.push({
        rank:   cells.rank || '',
        team:   cells.squad || cells.team || '',
        played: cells.games_played || cells.mp || '',
        won:    cells.wins         || cells.w  || '',
        drawn:  cells.draws        || cells.d  || '',
        lost:   cells.losses       || cells.l  || '',
        gf:     cells.goals_for    || cells.gf || '',
        ga:     cells.goals_against|| cells.ga || '',
        gd:     cells.goal_diff    || cells.gd || '',
        pts:    cells.points       || cells.pts|| ''
      });
    }
  }

  return rows.filter(r => r.team && r.pts);
}

export async function handleStandings(req, res) {
  const now = Date.now();

  if (cache.data && (now - cache.ts) < CACHE_TTL) {
    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache','HIT')
      .json(cache.data);
  }

  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);

    const response = await fetch(FBREF_URL, {
      signal: controller.signal,
      headers: {
        'User-Agent': 'Mozilla/5.0 (compatible; TuFutFemMX/1.0; +https://tufutfemmx.com)',
        'Accept': 'text/html',
        'Accept-Language': 'es-MX,es;q=0.9'
      }
    });
    clearTimeout(timer);

    if (!response.ok) throw new Error(`FBref returned ${response.status}`);
    const html = await response.text();

    const standings = parseStandings(html);

    if (standings.length === 0) {
      throw new Error('No se pudo parsear la tabla de FBref — el HTML puede haber cambiado');
    }

    cache.data = { standings, updatedAt: new Date().toISOString(), source: FBREF_URL };
    cache.ts   = now;

    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache','MISS')
      .json(cache.data);

  } catch (err) {
    console.error('[standings] scrape error:', err.message);
    if (cache.data) {
      return res.set('X-Cache','STALE').json(cache.data);
    }
    return res.status(502).json({
      error: 'No se pudieron obtener las posiciones',
      hint: 'FBref puede estar bloqueando el scraper. Revisa el User-Agent o usa un proxy.',
      detail: err.message
    });
  }
}
