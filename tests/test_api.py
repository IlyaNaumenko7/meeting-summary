"""Основной сценарий, граничные случаи и обработка ошибок."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm import (
    ProviderBadResponse,
    ProviderTimeout,
    ProviderUnavailable,
    get_provider,
)
from app.main import create_app

TRANSCRIPT = (
    "Договорились выпустить первую версию в пятницу. " "Аня подготовит макет, Борис проверит форму."
)
NO_TASKS = "Обсудили погоду и планы на отпуск."


@asynccontextmanager
async def client_with(provider: object) -> AsyncIterator[AsyncClient]:
    """Клиент с произвольным провайдером — для проверки ошибок."""
    application = create_app()
    application.dependency_overrides[get_provider] = lambda: provider
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def test_summary_and_tasks(client: AsyncClient) -> None:
    response = await client.post("/api/summarize", json={"transcript": TRANSCRIPT})

    assert response.status_code == 200
    body = response.json()
    assert "пятницу" in body["summary"]
    assert len(body["tasks"]) == 2
    assert body["tasks"][0]["assignee"] == "Аня"


async def test_release_date_is_not_task_deadline(client: AsyncClient) -> None:
    """Дата релиза не должна становиться сроком отдельных задач."""
    response = await client.post("/api/summarize", json={"transcript": TRANSCRIPT})

    for task in response.json()["tasks"]:
        assert task["due"] is None


async def test_no_tasks_returns_empty_list(client: AsyncClient) -> None:
    response = await client.post("/api/summarize", json={"transcript": NO_TASKS})

    assert response.status_code == 200
    assert response.json()["tasks"] == []


@pytest.mark.parametrize("text", ["", "   ", "\n\t  "])
async def test_blank_transcript_rejected(client: AsyncClient, text: str) -> None:
    response = await client.post("/api/summarize", json={"transcript": text})

    assert response.status_code == 422


async def test_too_long_transcript_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/summarize", json={"transcript": "а" * 20_001})

    assert response.status_code == 422


async def test_health_reports_demo_mode(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["demo"] is True


@pytest.mark.parametrize(
    "error, expected_status",
    [
        (ProviderTimeout("timeout"), 504),
        (ProviderUnavailable("down"), 502),
        (ProviderBadResponse("bad"), 502),
    ],
)
async def test_provider_errors_are_readable(error: Exception, expected_status: int) -> None:
    class Broken:
        async def complete(self, transcript: str) -> str:
            raise error

    async with client_with(Broken()) as ac:
        response = await ac.post("/api/summarize", json={"transcript": TRANSCRIPT})

    assert response.status_code == expected_status
    assert isinstance(response.json()["detail"], str)
    assert response.json()["detail"]


async def test_invalid_json_retries_then_fails() -> None:
    class Garbage:
        def __init__(self) -> None:
            self.calls = 0

        async def complete(self, transcript: str) -> str:
            self.calls += 1
            return "это не json"

    provider = Garbage()
    async with client_with(provider) as ac:
        response = await ac.post("/api/summarize", json={"transcript": TRANSCRIPT})

    assert response.status_code == 502
    assert provider.calls == 2
