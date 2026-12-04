# ArenaOS Architecture Decisions

## 1. Frontend Stack
- **Decision:** React + Vite + TypeScript + Tailwind CSS + Framer Motion + React Router.
- **Rationale:** Fast HMR, strict TypeScript contracts matching Pydantic schemas, and clean dark-themed component architecture.

## 2. Separate Bracket & Rating Service
- **Decision:** Pure Python modules in `backend/services/bracket/` and `backend/services/ratings/` exposed via a dedicated FastAPI service (`bracket-service` on port 8001) and also importable directly for unit testing and fallback.
- **Rationale:** Keeps CPU/algorithmic bracket generation and Elo calculations isolated and independently testable.

## 3. Password Hashing & Token Rotation
- **Decision:** Argon2id (`argon2-cffi`) for password hashing; short-lived JWT access tokens (15m) + opaque/JWT refresh tokens (7d) stored with token-family tracking in Redis/MongoDB for rotation and reuse detection.
- **Rationale:** Prevents replay attacks on stolen refresh tokens.

## 4. Concurrency & Idempotency
- **Decision:** Optimistic concurrency via a `version` integer field on `Match` documents; idempotency keys on `Payment` records and Razorpay webhook processing.
- **Rationale:** Ensures simultaneous score reports or duplicate webhooks never corrupt state.
