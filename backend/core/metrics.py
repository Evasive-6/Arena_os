"""Lightweight in-process observability metrics and middleware."""

import threading
import time
from collections import defaultdict
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class MetricsRegistry:
    """Thread-safe counter and latency accumulator for HTTP requests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.total_requests: int = 0
        self.requests_by_status: dict[str, int] = defaultdict(int)
        self.requests_by_path: dict[str, int] = defaultdict(int)
        self.total_duration_ms: float = 0.0

    def record(self, path: str, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self.total_requests += 1
            self.requests_by_status[str(status_code)] += 1
            self.requests_by_path[path] += 1
            self.total_duration_ms += duration_ms

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            avg_ms = (
                round(self.total_duration_ms / self.total_requests, 2)
                if self.total_requests > 0
                else 0.0
            )
            return {
                "total_requests": self.total_requests,
                "avg_latency_ms": avg_ms,
                "requests_by_status": dict(self.requests_by_status),
                "requests_by_path": dict(self.requests_by_path),
            }

    def reset(self) -> None:
        with self._lock:
            self.total_requests = 0
            self.requests_by_status.clear()
            self.requests_by_path.clear()
            self.total_duration_ms = 0.0


metrics_registry = MetricsRegistry()


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record request count and latency for every HTTP call."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        metrics_registry.record(request.url.path, response.status_code, duration_ms)
        return response
