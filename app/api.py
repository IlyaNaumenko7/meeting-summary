"""HTTP-слой: маршруты, статус-коды, понятные сообщения об ошибках."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import get_settings
from app.llm import (
    LLMProvider,
    ProviderBadResponse,
    ProviderTimeout,
    ProviderUnavailable,
    get_provider,
)
from app.schemas import HealthResponse, SummarizeRequest, SummaryResponse
from app.service import summarize

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


@router.post("/summarize", response_model=SummaryResponse)
async def summarize_meeting(
    payload: SummarizeRequest,
    provider: Annotated[LLMProvider, Depends(get_provider)],
) -> SummaryResponse:
    """Обрабатывает расшифровку и возвращает резюме со списком задач."""
    try:
        return await summarize(provider, payload.transcript)
    except ProviderTimeout as exc:
        logger.warning("Таймаут провайдера: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Модель не ответила вовремя. Попробуйте ещё раз.",
        ) from exc
    except ProviderUnavailable as exc:
        logger.warning("Провайдер недоступен: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Сервис обработки недоступен. Попробуйте повторить запрос.",
        ) from exc
    except ProviderBadResponse as exc:
        logger.warning("Некорректный ответ модели: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось разобрать ответ модели. Попробуйте ещё раз.",
        ) from exc


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Состояние и режим — интерфейс показывает плашку демо-режима."""
    settings = get_settings()
    demo = settings.llm_provider == "demo" or not settings.llm_api_key
    return HealthResponse(
        status="ok",
        provider="demo" if demo else settings.llm_provider,
        demo=demo,
        max_chars=settings.max_transcript_chars,
    )
