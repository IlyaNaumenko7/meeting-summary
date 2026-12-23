"""Фикстуры: ASGI-клиент с подменённым провайдером, без сети и без ключа."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

os.environ["LLM_PROVIDER"] = "demo"

from app.config import get_settings  # noqa: E402
from app.llm import FakeProvider, get_provider  # noqa: E402
from app.main import create_app  # noqa: E402

get_settings.cache_clear()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Провайдер подменяется через dependency_overrides — сеть не используется."""
    application = create_app()
    application.dependency_overrides[get_provider] = lambda: FakeProvider(delay=0)
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
