"""Провайдеры LLM за единым контрактом.

Demo-режим позволяет разрабатывать и тестировать приложение без ключа и без сети.
Реальный провайдер совместим с OpenAI Chat Completions, поэтому DeepSeek,
OpenRouter и прокси-реселлеры подключаются сменой base_url и model.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Protocol

import httpx

from app.config import get_settings
from app.prompts import SYSTEM_PROMPT, build_user_prompt


class ProviderError(Exception):
    """Базовая ошибка провайдера."""


class ProviderTimeout(ProviderError):
    """Провайдер не ответил за отведённое время."""


class ProviderUnavailable(ProviderError):
    """Провайдер недоступен или вернул ошибку."""


class ProviderBadResponse(ProviderError):
    """Провайдер вернул ответ неожиданной структуры."""


class LLMProvider(Protocol):
    """Контракт источника резюме."""

    async def complete(self, transcript: str) -> str:
        """Вернуть сырой текст ответа модели, ожидается JSON."""
        ...


class OpenAICompatProvider:
    """Реальный вызов через OpenAI-совместимый Chat Completions API.

    Клиент создаётся на время запроса и закрывается сразу после: приложение
    обрабатывает по одному обращению, держать пул соединений здесь не нужно.
    """

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout

    async def complete(self, transcript: str) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(transcript)},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("модель не ответила вовремя") from exc
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            raise ProviderUnavailable(f"провайдер вернул {code}") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("не удалось связаться с провайдером") from exc

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderBadResponse("неожиданная структура ответа") from exc

        if not isinstance(content, str) or not content.strip():
            raise ProviderBadResponse("пустой ответ модели")
        return content


class FakeProvider:
    """Детерминированная заглушка для демо и тестов.

    Не вызывает модель и не выдумывает сроки: due всегда None.
    Задержка имитирует сетевой вызов, чтобы индикатор загрузки был виден.
    """

    _TASK_RE = re.compile(
        r"""([А-ЯЁ][а-яё]+)\s+([а-яё]+(?:ет|ит|ят|ат)\b[^.!?,;\n]*)""",
        re.IGNORECASE,
    )

    def __init__(self, delay: float = 0.4) -> None:
        self._delay = delay

    async def complete(self, transcript: str) -> str:
        await asyncio.sleep(self._delay)
        text = " ".join(transcript.split())
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        summary = " ".join(sentences[:2]) or text[:200]
        if summary and not summary.endswith("."):
            summary += "."

        tasks = [
            {
                "action": match.group(2).strip().capitalize(),
                "assignee": match.group(1),
                "due": None,
            }
            for match in self._TASK_RE.finditer(text)
        ]
        return json.dumps({"summary": summary, "tasks": tasks}, ensure_ascii=False)


def get_provider() -> LLMProvider:
    """Фабрика провайдера. Возвращает объект, а не генератор — так проще подменять."""
    settings = get_settings()
    if settings.llm_provider == "demo" or not settings.llm_api_key:
        return FakeProvider()
    return OpenAICompatProvider(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout,
    )
