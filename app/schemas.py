"""Контракты входа и выхода. Pydantic — единственное место валидации."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.config import get_settings


class Task(BaseModel):
    """Задача из расшифровки.

    assignee и due намеренно nullable: если на встрече не назвали
    ответственного или срок, поля остаются пустыми, а не выдумываются.
    """

    action: str = Field(min_length=1, max_length=500)
    assignee: str | None = Field(default=None, max_length=120)
    due: str | None = Field(default=None, max_length=120)


class SummaryResponse(BaseModel):
    """Результат обработки: резюме и список задач."""

    summary: str = Field(min_length=1, max_length=4000)
    tasks: list[Task] = Field(default_factory=list)

    @field_validator("tasks", mode="before")
    @classmethod
    def _none_to_empty(cls, value: object) -> object:
        """Некоторые модели возвращают null вместо пустого списка."""
        return [] if value is None else value


class SummarizeRequest(BaseModel):
    """Текст встречи. Пустой и состоящий из пробелов ввод отклоняется."""

    transcript: str

    @field_validator("transcript")
    @classmethod
    def _validate_transcript(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Введите текст встречи")
        limit = get_settings().max_transcript_chars
        if len(text) > limit:
            raise ValueError(f"Текст длиннее {limit} символов, сократите его")
        return text


class HealthResponse(BaseModel):
    """Состояние сервиса для интерфейса."""

    status: str
    provider: str
    demo: bool
    max_chars: int
