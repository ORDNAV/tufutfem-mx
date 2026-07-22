# Tu Fut Fem MX

Web platform dedicated to Mexican women's football (Liga MX Femenil): live scores,
standings, news and video, served by a small hardened Node/Express backend behind Caddy.

## Stack
- **Frontend:** single-page site (`tufutfemmx.html` + `backend/public/`)
- **Backend:** Node.js + Express with `helmet`, a CORS allow-list, rate limiting and in-memory caching
- **External APIs:** API-Football (scores/standings), YouTube Data API v3 (videos)
- **Infra:** Docker + docker-compose, Caddy reverse proxy (automatic HTTPS)

## Run locally
```bash
cd backend
cp .env.example .env    # fill in your own API keys
npm install
npm start
```

## Configuration
All secrets are read from environment variables — see `backend/.env.example`.
No credentials are committed to this repository.

## License
MIT — see [LICENSE](LICENSE).
