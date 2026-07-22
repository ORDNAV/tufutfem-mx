# TuFutFem MX — Security Implementation

## Layers in place

### 1. HTTP Security Headers (Helmet.js)
Configured in `backend/server.js`. Every response includes:

| Header | Value | Purpose |
|---|---|---|
| `Content-Security-Policy` | Strict allowlist | Blocks XSS, inline script injection |
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload` | Forces HTTPS for 2 years |
| `X-Frame-Options` | `SAMEORIGIN` | Blocks clickjacking |
| `X-Content-Type-Options` | `nosniff` | Prevents MIME sniffing |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Limits referrer data leakage |
| `Permissions-Policy` | Restricts camera/mic/geolocation | Reduces attack surface |

### 2. Rate Limiting (express-rate-limit)
Two tiers:
- **Global API limiter**: 200 requests / 15 min per IP on all `/api/*` routes
- **Per-endpoint limiter**: 30 requests / 60 sec on news, scores, videos

Responses include `RateLimit-*` headers so clients can back off gracefully.

### 3. CORS
- Allowlist-based: only origins in `ALLOWED_ORIGINS` env var are permitted
- No wildcard `*` in production
- Only `GET`, `HEAD`, `OPTIONS` methods allowed

### 4. Input Validation
- All query params are ignored or sanitized before use
- Article links from RSS are validated to start with `http://` or `https://`
- All user-facing text is passed through `textContent` (no `innerHTML` on untrusted data)
- Newsletter email validated by regex on both client and server

### 5. Secret Management
- API keys stored only in `.env` file (never committed to git)
- `.gitignore` explicitly lists `.env`
- Docker reads env vars at runtime, not build time
- No secrets in HTML, JavaScript, or logs

### 6. Docker Security
- Non-root user (`tff`) runs the Node process
- Alpine base image (minimal attack surface, ~5MB OS)
- Two-stage build (dev tools not in production image)
- Resource limits set in `docker-compose.yml`
- Healthcheck endpoint for container orchestration

### 7. HTTPS (Caddy)
- Caddy automatically obtains and renews Let's Encrypt certificates
- TLS 1.2+ only
- HTTP → HTTPS redirect included
- HSTS preload ready

### 8. Frontend Security
- No `eval()`, no `document.write()`
- `target="_blank"` links include `rel="noopener noreferrer"`
- `sanitizeText()` function converts all dynamic content through `textContent` before insertion
- SofaScore iframe uses `sandbox` attribute to restrict permissions
- Search input sanitized before use

---

## Pre-Launch Security Checklist

Run this before going live:

- [ ] `.env` is NOT tracked by git (`git status` shows no `.env`)
- [ ] `ALLOWED_ORIGINS` set to your real domain (not localhost)
- [ ] `NODE_ENV=production` in docker-compose environment
- [ ] HTTPS working: `curl -I https://tufutfemmx.com` returns `200`
- [ ] HSTS header present in production response
- [ ] Rate limiting verified: `for i in {1..35}; do curl -s -o /dev/null -w "%{http_code}\n" https://tufutfemmx.com/api/news; done` — should see `429` around request 31
- [ ] No `.env` in `https://tufutfemmx.com/.env` (returns 404, not 200)
- [ ] `https://tufutfemmx.com/health` returns `{"status":"ok"}` without leaking env vars
- [ ] API Football key rotated if it was ever visible in logs or code
- [ ] YouTube API key restricted to your domain in Google Cloud Console

---

## Responsible Disclosure

If you discover a security vulnerability, please email: contacto@tufutfemmx.com  
Do not open a public GitHub issue for security reports.
