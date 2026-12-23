"""Бизнес-логика: вызов модели, разбор JSON, одна повторная попытка."""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from app.llm import LLMProvider, ProviderBadResponse
from app.prompts import RETRY_REMINDER
from app.schemas import SummaryResponse

logger = logging.getLogger(__name__)


def _extract_json(raw: str) -> dict[str, object]:
    """Достаёт JSON, даже если модель обернула его в markdown-блок."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ProviderBadResponse("в ответе нет JSON") from None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ProviderBadResponse("не удалось разобрать JSON") from exc

    if not isinstance(parsed, dict):
        raise ProviderBadResponse("ожидался JSON-объект")
    return parsed


async def summarize(provider: LLMProvider, transcript: str) -> SummaryResponse:
    """Строит резюме. При невалидном JSON делает одну повторную попытку."""
    last_error: Exception | None = None
    for attempt in range(2):
        text = transcript if attempt == 0 else transcript + RETRY_REMINDER
        raw = await provider.complete(text)
        try:
            return SummaryResponse.model_validate(_extract_json(raw))
        except (ProviderBadResponse, ValidationError) as exc:
            last_error = exc
            logger.warning("Попытка %s: невалидный ответ: %s", attempt + 1, exc)

    raise ProviderBadResponse("модель вернула невалидный результат") from last_error
