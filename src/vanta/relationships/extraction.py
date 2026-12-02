"""Evidence-checked extraction of meaningful per-user relationship events."""

import json
import logging
import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from vanta.models.base import GenerationRequest, LLMProvider, ModelProviderError
from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipSignal,
)

logger = logging.getLogger(__name__)
_RELATIONSHIP_HINTS = re.compile(
    r"обид|задел|извин|прости|прощ|границ|не хочу|не пиши|отстань|"
    r"перестал|скуч|рад видеть|приятно общ|спасибо|разочар|злюсь|"
    r"сердит|ссор|поссор|поддерж|довер|предал|сблиз|отношен|"
    r"важен|важна|уважа|неприятно|мне больно|не трогай",
    re.IGNORECASE,
)


def may_contain_relationship_event(user_message: str, assistant_message: str) -> bool:
    """Avoid an extra model call for ordinary turns with no relationship signal."""
    return bool(_RELATIONSHIP_HINTS.search(f"{user_message}\n{assistant_message}"))


class RelationshipEvidenceActor(StrEnum):
    USER = "user"
    VANTA = "vanta"


class RelationshipCandidate(BaseModel):
    """One candidate relationship event, grounded in an exact source quotation."""

    model_config = ConfigDict(extra="forbid")

    signal: RelationshipSignal | None = None
    event_description: str | None = Field(default=None, max_length=2_000)
    evidence_text: str | None = Field(default=None, max_length=2_000)
    evidence_actor: RelationshipEvidenceActor | None = None
    observed_user_response: str | None = Field(default=None, max_length=2_000)
    vanta_interpretation: str | None = Field(default=None, max_length=2_000)
    interpretation_confidence: InterpretationConfidence = InterpretationConfidence.UNKNOWN
    unresolved: bool = False

    @field_validator(
        "event_description",
        "evidence_text",
        "observed_user_response",
        "vanta_interpretation",
    )
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split()).strip()
        return cleaned or None


async def extract_relationship_candidate(
    provider: LLMProvider,
    *,
    user_message: str,
    assistant_message: str,
) -> RelationshipCandidate | None:
    """Return a relationship event only when its evidence is verbatim and attributable."""
    request = GenerationRequest(
        system_instruction=(
            "Ты — осторожный модуль фиксации истории отношений персонажа VANTA. "
            "Не оценивай человека числом и не выдумывай его чувства. "
            "Фиксируй только действительно значимые события: конфликт, извинение, "
            "границу, дистанцию, сближение, важный совместный момент или наблюдение. "
            "Обычная любезность и бытовая беседа не являются событием. "
            "Отделяй наблюдаемое событие от интерпретации VANTA. "
            "evidence_text обязан быть дословной непрерывной цитатой из одного "
            "из двух текущих сообщений. evidence_actor должен указывать автора этой "
            "цитаты: user или vanta. observed_user_response, если задано, тоже "
            "должно быть дословной цитатой из сообщения пользователя. "
            "Если события нет или нельзя привести точную цитату, верни signal=null "
            "и остальные поля null/по умолчанию. Не включай в интерпретацию "
            "диагнозы, догадки о скрытых мотивах или категоричные выводы."
        ),
        prompt=(
            "Определи, есть ли в этом обмене значимое событие отношений. "
            "Верни только JSON с полями signal, event_description, evidence_text, "
            "evidence_actor, observed_user_response, vanta_interpretation, "
            "interpretation_confidence, unresolved. "
            "signal: positive_moment, conflict, apology, boundary, distance, "
            "reconnection, milestone, observation или null. "
            "interpretation_confidence: unknown, low, moderate, high.\n"
            + json.dumps(
                {
                    "user_message": user_message[:2500],
                    "vanta_message": assistant_message[:2500],
                },
                ensure_ascii=False,
            )
        ),
        temperature=0.1,
        max_output_tokens=1_024,
    )
    try:
        result = await provider.generate(request)
        raw = result.text.strip()
        if raw.startswith(chr(96) * 3):
            raw = raw.removeprefix(chr(96) * 3 + "json").removeprefix(
                chr(96) * 3
            ).removesuffix(chr(96) * 3).strip()
        candidate = RelationshipCandidate.model_validate_json(raw)
    except (ModelProviderError, ValidationError, ValueError):
        logger.warning("Relationship extractor returned no valid event")
        return None
    except Exception:
        logger.exception("Unexpected relationship extraction failure")
        return None

    if candidate.signal is None:
        return None
    if not candidate.event_description or not candidate.evidence_text:
        return None
    if candidate.evidence_actor is RelationshipEvidenceActor.USER:
        if candidate.evidence_text not in user_message:
            return None
    elif candidate.evidence_actor is RelationshipEvidenceActor.VANTA:
        if candidate.evidence_text not in assistant_message:
            return None
    else:
        return None
    if (
        candidate.observed_user_response is not None
        and candidate.observed_user_response not in user_message
    ):
        return None
    return candidate
