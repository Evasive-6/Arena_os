# ArenaOS

A real-time esports tournament operating system built with **FastAPI**, **MongoDB**, **Redis**, **React**, **TypeScript**, **Tailwind CSS**, and **Framer Motion**.

## Architecture

```mermaid
flowchart LR
    Client["React + Vite + Tailwind Client"] -->|REST + JWT| API["FastAPI Core API (:8000)"]
    Client -->|WebSocket| API
    API -->|Motor Async| Mongo[("MongoDB 7")]
    API -->|Cache / Rate Limit / PubSub| Redis[("Redis 7")]
    API -->|Brackets & Elo| BracketSvc["Bracket & Rating Service (:8001)"]
    Razorpay["Razorpay"] -->|HMAC Webhook| API
    API -->|Async Background Recap| LLM["LLM API"]
```

See [docs/architecture.md](docs/architecture.md) and [docs/decisions.md](docs/decisions.md) for full details.

## Features
- **Auth & RBAC**: Argon2id password hashing, short-lived JWT access tokens, rotating refresh tokens with family reuse revocation, Redis sliding-window rate limiting, and `player` / `organizer` / `admin` roles.
- **Teams & Scrims**: One team per game per user, captain-only roster & email/username invites, and Elo-proximity scrim finder.
- **Bracket Engine (2–32+ teams)**: Single Elimination (rating-seeded + top-seed byes), Double Elimination (Winners, Losers, Grand Final & Reset), Round Robin (circle schedule + head-to-head standings), and mid-tournament forfeit withdrawal propagation.
- **Real-Time Matches & Disputes**: Optimistic concurrency (`version` field) score reporting, opposing-captain confirmation/dispute, organizer resolution with immutable `audit_logs`, and WebSocket fan-out via Redis pub/sub.
- **Elo Ratings & Leaderboard**: Automated team & player Elo updates, rating history chart, and Redis-cached game leaderboards.
- **Razorpay Payments**: Server-side HMAC-SHA256 checkout & webhook verification, idempotency keys, and admin refunds.
- **AI Recaps & Anomaly Detection**: Non-blocking LLM match recaps & tournament summaries (with timeouts & fallback) plus pure statistical upset anomaly flagging.

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Core API & Swagger Docs: `http://localhost:8000/docs`
- Bracket & Rating Microservice: `http://localhost:8001/docs`

## Running Tests Locally

### Backend (`pytest` + `ruff`)
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
ruff check .
pytest --cov=core --cov=services --cov=routers --cov=models --cov=schemas --cov-report=term-missing
```

### Frontend (`Vitest` + `Vite`)
```bash
cd frontend
npm install
npm test
npm run build
```

### Load Testing (`k6`)
```bash
k6 run tests/load/k6_arenaos.js
```
