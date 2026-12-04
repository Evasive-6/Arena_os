"""Shared pytest fixtures for ArenaOS backend tests."""

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.metrics import metrics_registry  # noqa: E402
from main import create_app  # noqa: E402


@pytest.fixture(autouse=True)
def reset_metrics() -> None:
    """Ensure metrics start clean for every test."""
    metrics_registry.reset()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Provide an AsyncClient wired to the FastAPI app without external DB lifespan."""
    app = create_app(use_lifespan=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
