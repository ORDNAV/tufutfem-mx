'use strict';
/**
 * GET /api/news
 * Aggregates 3 Google News RSS feeds for Mexican women's football.
 * No API key required. 5-minute in-memory cache.
 */

const CACHE_TTL = parseInt(process.env.CACHE_TTL_NEWS || '300000', 10); // 5 min
const cache = { data: null, ts: 0, error: null };

const FEEDS = [
  { query: 'liga mx femenil',            label: 'Liga MX Femenil' },
  { query: 'seleccion mexicana femenil', label: 'Selección' },
  { query: 'futbol femenil mexico',      label: 'Fútbol Femenil' }
];

const MAX_ARTICLES = 24;

function buildRssUrl(query) {
  const q = encodeURIComponent(query);
  return `https://news.google.com/rss/search?q=${q}&hl=es-MX&gl=MX&ceid=MX:es`;
}

function parseXml(xml) {
  const items  = [];
  const seen   = new Set();
  const regex  = /<item>([\s\S]*?)<\/item>/g;
  let   match;

  while ((match = regex.exec(xml)) !== null) {
    const block = match[1];
    const get = (tag) => {
      const m = block.match(new RegExp(`<${tag}[^>]*><!\\[CDATA\\[([\\s\\S]*?)\\]\\]><\\/${tag}>|<${tag}[^>]*>([^<]*)<\\/${tag}>`));
      return m ? (m[1] || m[2] || '').trim() : '';
    };

    const title   = get('title');
    const link    = get('link') || block.match(/<link[^>]*>([^<]+)<\/link>/)?.[1]?.trim() || '';
    const pubDate = get('pubDate');
    const source  = get('source');

    if (!title || seen.has(title)) continue;
    seen.add(title);

    // Validate link is http(s)
    const safeLink = /^https?:\/\//.test(link) ? link : '';
    items.push({ title, link: safeLink, pubDate, source });
  }
  return items;
}

async function fetchFeed(query) {
  const url = buildRssUrl(query);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 7000);
  try {
    const res = await fetch(url, {
      signal: controller.signal,
      headers: { 'User-Agent': 'TuFutFemMX/1.0 (+https://tufutfemmx.com)' }
    });
    if (!res.ok) throw new Error(`RSS ${res.status}`);
    const xml = await res.text();
    return parseXml(xml);
  } finally {
    clearTimeout(timer);
  }
}

export async function handleNews(req, res) {
  const now = Date.now();

  // Return cached data if fresh
  if (cache.data && (now - cache.ts) < CACHE_TTL) {
    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache', 'HIT')
      .json(cache.data);
  }

  try {
    const results = await Promise.allSettled(FEEDS.map(f => fetchFeed(f.query)));
    const seen    = new Set();
    const articles = [];

    results.forEach(r => {
      if (r.status !== 'fulfilled') return;
      r.value.forEach(a => {
        if (!seen.has(a.title)) {
          seen.add(a.title);
          articles.push(a);
        }
      });
    });

    const sorted = articles
      .sort((a, b) => new Date(b.pubDate) - new Date(a.pubDate))
      .slice(0, MAX_ARTICLES);

    cache.data = sorted;
    cache.ts   = now;

    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache', 'MISS')
      .json(sorted);

  } catch (err) {
    console.error('[news] fetch error:', err.message);

    // Stale fallback — never send an empty response if we have old data
    if (cache.data) {
      return res
        .set('Cache-Control', 'no-cache')
        .set('X-Cache', 'STALE')
        .json(cache.data);
    }

    return res.status(502).json({ error: 'No se pudo obtener noticias', detail: err.message });
  }
}
