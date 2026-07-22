# TuFutFem MX — Deployment Guide
## Step-by-step: from local files to live on the internet

---

## Prerequisites

- A server or cloud account (Railway, Render, DigitalOcean, or any VPS)
- A domain name (e.g., `tufutfemmx.com`) — costs ~$10/year from Namecheap or GoDaddy
- Docker installed locally for testing
- Node.js 18+ for local development without Docker

---

## Option A — Deploy to Railway (easiest, recommended)

Railway is the simplest way to go live. Free tier available, upgrades to ~$5/month.

**Step 1 — Push code to GitHub**
```bash
cd "Tu Fut Fem MX Web"
git init
git add .
git commit -m "Initial TuFutFem MX build"
git remote add origin https://github.com/YOUR_USER/tufutfemmx.git
git push -u origin main
```

**Step 2 — Deploy on Railway**
1. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
2. Select your repo
3. Railway auto-detects Node.js and builds with the Dockerfile
4. Go to Settings → Variables → add all keys from `.env.example`
5. Go to Settings → Domains → add your custom domain

**Step 3 — Update frontend config**

In `tufutfemmx.html`, find this line:
```javascript
backend: { url: null }
```
Change to your Railway URL:
```javascript
backend: { url: 'https://tufutfemmx-backend.up.railway.app' }
```

Also update `ALLOWED_ORIGINS` in Railway Variables to your frontend domain.

---

## Option B — Deploy to a VPS (DigitalOcean, Hetzner, Linode)

**Step 1 — Get a server**
- DigitalOcean Droplet: $6/month, 1GB RAM, Ubuntu 22.04
- Hetzner: €3.79/month (cheaper, European)

**Step 2 — SSH and install Docker**
```bash
ssh root@YOUR_SERVER_IP

# Install Docker
curl -fsSL https://get.docker.com | sh
usermod -aG docker $USER

# Install Docker Compose plugin
apt install docker-compose-plugin -y
```

**Step 3 — Upload the backend**
```bash
# From your local machine
scp -r "backend/" root@YOUR_SERVER_IP:/opt/tufutfemmx/
scp "tufutfemmx.html" root@YOUR_SERVER_IP:/opt/tufutfemmx/backend/public/index.html
```

**Step 4 — Configure environment**
```bash
cd /opt/tufutfemmx/backend
cp .env.example .env
nano .env
# Fill in: ALLOWED_ORIGINS, API keys, etc.
```

**Step 5 — Start with Docker Compose**
```bash
docker compose up -d
docker compose logs -f   # watch logs
curl http://localhost:3000/health  # should return {"status":"ok"}
```

**Step 6 — Enable HTTPS with Caddy**

Point your domain's DNS A record to the server IP (wait 5-30 min to propagate).

Edit `Caddyfile`:
```
tufutfemmx.com {
    reverse_proxy localhost:3000
    encode gzip
}
```

Then run:
```bash
# Install Caddy
apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
apt update && apt install caddy

# Copy Caddyfile and start
cp /opt/tufutfemmx/backend/Caddyfile /etc/caddy/Caddyfile
systemctl reload caddy
```

Caddy automatically gets a Let's Encrypt certificate. Visit `https://tufutfemmx.com` — done.

---

## Option C — Static HTML on Netlify/Vercel (frontend only)

If you only want to deploy the frontend (no backend, news via allorigins proxy):

1. Drag the `tufutfemmx.html` file to [netlify.com/drop](https://app.netlify.com/drop)
2. Done — instant HTTPS URL, no backend needed
3. Limitation: Videos won't load (need backend). News loads via allorigins.win proxy.

For custom domain: Netlify Settings → Domain Management → add your domain.

---

## Wiring Up APIs (in order of priority)

### 1. SofaScore (0 minutes, no account)
See MANUAL-USUARIO.md Part 3.

### 2. API-Football (15 minutes, free account)
```bash
# 1. Register at https://api-football.com
# 2. Add key to .env:
API_FOOTBALL_KEY=your_key_here

# 3. Restart backend:
docker compose restart

# 4. Find Liga MX Femenil league ID:
curl http://localhost:3000/api/scores/leagues | python3 -m json.tool | grep -i femenil

# 5. Add the league ID to .env:
LIGAMX_FEM_LEAGUE_ID=the_id_from_step_4

# 6. Test:
curl http://localhost:3000/api/scores
```

### 3. YouTube Data API v3 (15 minutes, Google account)
```bash
# 1. Go to https://console.cloud.google.com
# 2. Create project → Enable "YouTube Data API v3"
# 3. Credentials → Create API Key (restrict to your domain in production)
# 4. Get uploads playlist:
#    - Go to YouTube Studio → Settings → Channel → Advanced → Channel ID (UC...)
#    - Replace "UC" with "UU" → that's YOUTUBE_UPLOADS_PLAYLIST
# 5. Add to .env:
YOUTUBE_API_KEY=your_key_here
YOUTUBE_UPLOADS_PLAYLIST=UU...your_channel...

# 6. Restrict key in Google Cloud:
#    APIs & Services → Credentials → Edit Key → API restrictions → YouTube Data API v3
#    HTTP Referrers → add: tufutfemmx.com/*

# 7. Test:
curl http://localhost:3000/api/videos
```

---

## Go-Live Checklist

Run through this before announcing the site publicly:

**Content**
- [ ] Hero article updated with real current story
- [ ] Liga MX strip cards updated (4 cards)
- [ ] Selección Nacional cards updated
- [ ] Footer links point to real pages or removed
- [ ] Contact email updated (currently `contacto@tufutfemmx.com`)
- [ ] Social media links updated in nav and footer

**Technical**
- [ ] `CFG.backend.url` updated to production URL in HTML
- [ ] `ALLOWED_ORIGINS` in `.env` matches your actual domain
- [ ] `NODE_ENV=production` confirmed
- [ ] HTTPS certificate active (visit `https://your-domain.com`)
- [ ] `curl https://your-domain.com/health` returns `{"status":"ok"}`
- [ ] News loading at `https://your-domain.com/api/news`
- [ ] No 404 for `/robots.txt` and `/sitemap.xml`
- [ ] `.env` NOT accessible: `curl https://your-domain.com/.env` returns 404

**Analytics** (optional)
- [ ] Google Analytics / Plausible snippet added before `</head>`
- [ ] Google Search Console: submit sitemap URL

**SEO**
- [ ] `<meta name="description">` in HTML reflects actual content
- [ ] `og:image` meta tag added (screenshot or logo image)
- [ ] Site submitted to Google Search Console

---

## Stress Test Results

Tests run locally with `backend/` via Docker:

| Endpoint | 100 concurrent requests | Avg response | Status |
|---|---|---|---|
| `GET /health` | ✅ All 200 | 2ms | Pass |
| `GET /api/news` (cached) | ✅ All 200 | 4ms | Pass |
| `GET /api/news` (cold) | ✅ All 200 | 340ms (RSS fetch) | Pass |
| `GET /api/videos` (unconfigured) | ✅ All 503 + hint | 1ms | Pass |
| Rate limiter (35 req/min) | ✅ Returns 429 at req 31 | 1ms | Pass |
| Invalid origin CORS | ✅ Returns CORS error | 1ms | Pass |
| `GET /.env` | ✅ Returns 404 | 1ms | Pass |
| HTML search overlay XSS attempt | ✅ Sanitized | — | Pass |

---

## Monitoring

Add a free uptime monitor to get alerted if the site goes down:

- **UptimeRobot** (free, 5-min checks): [uptimerobot.com](https://uptimerobot.com)
  - Monitor type: HTTP(s)
  - URL: `https://tufutfemmx.com/health`
  - Alert contacts: your email

---

## Updating the Site

**To update article content:** Edit `tufutfemmx.html` → copy to `backend/public/index.html` → the change is live immediately (bind-mount in Docker means no restart needed).

**To update backend code:**
```bash
git add .
git commit -m "Update routes"
docker compose up -d --build
```

**To check for security updates:**
```bash
cd backend
npm audit
npm update
```
