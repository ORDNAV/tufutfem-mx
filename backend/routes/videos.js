'use strict';
/**
 * GET /api/videos
 * Fetches latest uploads from a YouTube channel via the playlistItems endpoint.
 * Costs 1 unit/call (vs 100 for search). At 1 call/10min = ~144 units/day.
 *
 * Requires:
 *   YOUTUBE_API_KEY            — from Google Cloud Console
 *   YOUTUBE_UPLOADS_PLAYLIST   — replace "UC" prefix with "UU" in the Channel ID
 */

const API_KEY    = process.env.YOUTUBE_API_KEY            || '';
const PLAYLIST   = process.env.YOUTUBE_UPLOADS_PLAYLIST   || '';
const CACHE_TTL  = parseInt(process.env.CACHE_TTL_VIDEOS  || '600000', 10); // 10 min

const cache = { data: null, ts: 0 };

export async function handleVideos(req, res) {
  if (!API_KEY || !PLAYLIST) {
    return res.status(503).json({
      error: 'YouTube API no configurado',
      hint: 'Agrega YOUTUBE_API_KEY y YOUTUBE_UPLOADS_PLAYLIST al .env'
    });
  }

  const now = Date.now();
  if (cache.data && (now - cache.ts) < CACHE_TTL) {
    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache','HIT')
      .json(cache.data);
  }

  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);

    const url = new URL('https://www.googleapis.com/youtube/v3/playlistItems');
    url.searchParams.set('part', 'snippet');
    url.searchParams.set('playlistId', PLAYLIST);
    url.searchParams.set('maxResults', '9');
    url.searchParams.set('key', API_KEY);

    const res2 = await fetch(url.toString(), {
      signal: controller.signal,
      headers: { Accept: 'application/json' }
    });
    clearTimeout(timer);

    if (!res2.ok) {
      const body = await res2.text();
      throw new Error(`YouTube API ${res2.status}: ${body.slice(0,120)}`);
    }

    const data = await res2.json();

    const videos = (data.items || []).map(item => {
      const snip = item.snippet || {};
      const videoId = snip.resourceId?.videoId || '';
      return {
        videoId,
        title:       snip.title       || '',
        description: (snip.description || '').slice(0, 200),
        thumbnail:   snip.thumbnails?.high?.url || snip.thumbnails?.medium?.url || '',
        publishedAt: snip.publishedAt || ''
      };
    }).filter(v => v.videoId && !v.title.includes('Private video'));

    cache.data = videos;
    cache.ts   = now;

    return res
      .set('Cache-Control', `public, max-age=${Math.floor(CACHE_TTL/1000)}`)
      .set('X-Cache','MISS')
      .json(videos);

  } catch (err) {
    console.error('[videos] fetch error:', err.message);
    if (cache.data) {
      return res.set('X-Cache','STALE').json(cache.data);
    }
    return res.status(502).json({ error: 'Error obteniendo videos', detail: err.message });
  }
}
