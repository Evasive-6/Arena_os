# ArenaOS System Architecture

```mermaid
flowchart LR
    Client["React + Vite + Tailwind Client"] -->|REST + JWT| API["FastAPI Core API (:8000)"]
    Client -->|WebSocket + WS Token| API
    API -->|CRUD & Indexes| Mongo[("MongoDB 7")]
    API -->|Cache, Rate Limit, Refresh JTI, Pub/Sub| Redis[("Redis 7")]
    API -->|Generate Bracket / Elo| BracketSvc["Bracket & Rating Service (:8001)"]
    Razorpay["Razorpay Gateway"] -->|Signed Webhook HMAC| API
    API -->|Async Background Recap + Timeout| LLM["LLM API"]
```

## Key Flows
1. **Authentication**: Short-lived JWT access tokens + rotating refresh tokens tracked by `family_id` in Redis for reuse detection.
2. **Bracket & Ratings**: Pure Python engines (`services/bracket` and `services/ratings`) also exposed on `bracket-service` (`:8001`).
3. **Match Lifecycle**: Optimistic concurrency (`version` field) on score reports, opposing-captain confirmation or dispute, organizer resolution with `audit_logs`, statistical anomaly flagging, and non-blocking AI recaps.
4. **Real-Time Fan-Out**: Redis pub/sub (`ws:tournament:{id}`) broadcasts updates across API instances to authenticated WebSocket clients with heartbeat pings and `resync` on connect.
5. **Payments**: Server-side Razorpay HMAC-SHA256 verification and idempotent webhook processing (`idempotency_key` + `status == paid` guard).
