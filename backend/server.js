'use strict';

// ─── Load env ────────────────────────────────────────────────────
// In production, environment variables are set via Docker / hosting platform.
// Locally: copy .env.example → .env and fill in values.
try {
  const fs = await import('fs');
  if (fs.existsSync('.env')) {
    const lines = fs.readFileSync('.env','utf8').split('\n');
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#')) continue;
      const eq = trimmed.indexOf('=');
      if (eq === -1) continue;
      const key = trimmed.slice(0,eq).trim();
      const val = trimmed.slice(eq+1).trim().replace(/^["']|["']$/g,'');
      if (key && !(key in process.env)) process.env[key] = val;
    }
  }
} catch { /* env file optional */ }

import express   from 'express';
import helmet    from 'helmet';
import cors      from 'cors';
import rateLimit from 'express-rate-limit';
import path      from 'path';
import { fileURLToPath } from 'url';

// Route handlers
import { handleNews }             from './routes/news.js';
import { handleScores, handleLeagues } from './routes/scores.js';
import { handleVideos }           from './routes/videos.js';
import { handleStandings }        from './routes/standings.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT      = parseInt(process.env.PORT || '3000', 10);
const ENV       = process.env.NODE_ENV || 'development';
const IS_PROD   = ENV === 'production';

// ─── Allowed origins ─────────────────────────────────────────────
const ALLOWED_ORIGINS = (process.env.ALLOWED_ORIGINS || 'http://localhost:3000')
  .split(',').map(s => s.trim()).filter(Boolean);

// ─── App ─────────────────────────────────────────────────────────
const app = express();

// ── Trust proxy (needed behind nginx / Railway / Render)
app.set('trust proxy', 1);

// ── Security headers (Helmet)
app.use(helmet({
  contentSecurityPolicy: {
    directives: {
      defaultSrc:  ["'self'"],
      scriptSrc:   ["'self'", "'unsafe-inline'", 'fonts.googleapis.com'],
      styleSrc:    ["'self'", "'unsafe-inline'", 'fonts.googleapis.com', 'fonts.gstatic.com'],
      fontSrc:     ["'self'", 'fonts.gstatic.com'],
      imgSrc:      ["'self'", 'data:', 'https:'],
      connectSrc:  ["'self'"],
      frameSrc:    ["'self'", 'widgets.sofascore.com', 'www.youtube.com'],
      mediaSrc:    ["'self'"],
      objectSrc:   ["'none'"],
      baseUri:     ["'self'"],
      formAction:  ["'self'"]
    }
  },
  hsts: IS_PROD ? { maxAge: 63072000, includeSubDomains: true, preload: true } : false,
  referrerPolicy: { policy: 'strict-origin-when-cross-origin' }
}));

// Remove powered-by header
app.disable('x-powered-by');

// ── CORS
app.use(cors({
  origin: (origin, cb) => {
    // Allow requests with no origin (mobile apps, curl, server-to-server)
    if (!origin) return cb(null, true);
    if (ALLOWED_ORIGINS.includes(origin)) return cb(null, true);
    cb(Object.assign(new Error(`CORS: origin ${origin} not allowed`), { status: 403 }));
  },
  methods: ['GET', 'HEAD', 'OPTIONS'],
  allowedHeaders: ['Content-Type', 'Accept'],
  optionsSuccessStatus: 204
}));

// ── Global rate limiter
const globalLimiter = rateLimit({
  windowMs: parseInt(process.env.RATE_LIMIT_WINDOW_MS || '900000', 10),
  max:      parseInt(process.env.RATE_LIMIT_MAX       || '200',    10),
  standardHeaders: 'draft-7',
  legacyHeaders:   false,
  message: { error: 'Demasiadas solicitudes. Intenta de nuevo en unos minutos.' }
});
app.use('/api', globalLimiter);

// ── Strict API rate limiter (news/scores/videos)
const apiLimiter = rateLimit({
  windowMs: 60_000,
  max: 30,
  standardHeaders: 'draft-7',
  legacyHeaders: false,
  message: { error: 'Demasiadas solicitudes al API. Intenta en 60 segundos.' }
});

// ── Body parser (small limit, API is GET-only)
app.use(express.json({ limit: '10kb' }));

// ── Request logger (stdout only)
app.use((req, _res, next) => {
  if (!IS_PROD || req.path.startsWith('/api')) {
    console.info(`[${new Date().toISOString()}] ${req.method} ${req.path}`);
  }
  next();
});

// ─── Static files ─────────────────────────────────────────────────
app.use(express.static(path.join(__dirname, 'public'), {
  maxAge: IS_PROD ? '1h' : 0,
  etag: true,
  setHeaders(res, filePath) {
    if (filePath.endsWith('.html')) {
      res.setHeader('Cache-Control', 'no-cache');
    }
  }
}));

// ─── API Routes ───────────────────────────────────────────────────

// Health check — always works, no rate limit
app.get('/health', (_req, res) => {
  res.json({
    status:  'ok',
    version: '1.0.0',
    env:     ENV,
    uptime:  Math.round(process.uptime()),
    ts:      new Date().toISOString()
  });
});

// News — Google News RSS aggregator
app.get('/api/news', apiLimiter, handleNews);

// Scores — API-Football proxy
app.get('/api/scores',          apiLimiter, handleScores);
app.get('/api/scores/leagues',  apiLimiter, handleLeagues);

// Videos — YouTube Data API v3
app.get('/api/videos', apiLimiter, handleVideos);

// Standings — FBref scraper
app.get('/api/standings', apiLimiter, handleStandings);

// ─── Block sensitive paths (dotfiles, config files)
app.get(/^\/\.|^\/(\.env|\.git|package\.json|server\.js|Dockerfile|docker-compose)/i, (_req, res) => {
  res.status(404).json({ error: 'Not found' });
});

// ─── SPA fallback (serve index.html for unknown HTML routes)
app.get('*', (req, res, next) => {
  if (req.path.startsWith('/api')) return next();
  const index = path.join(__dirname, 'public', 'index.html');
  res.sendFile(index, err => { if (err) next(); });
});

// ─── 404 ──────────────────────────────────────────────────────────
app.use((_req, res) => {
  res.status(404).json({ error: 'Ruta no encontrada' });
});

// ─── Error handler ────────────────────────────────────────────────
// eslint-disable-next-line no-unused-vars
app.use((err, _req, res, _next) => {
  const status = err.status || 500;
  const msg    = IS_PROD ? 'Error interno del servidor' : err.message;
  console.error('[ERROR]', err.message, err.stack?.split('\n')[1]);
  res.status(status).json({ error: msg });
});

// ─── Start ───────────────────────────────────────────────────────
app.listen(PORT, () => {
  console.info('[TFF] Server running on port ' + PORT + ' (' + ENV + ')');
});

export default app;
