"""Tests for evidence-checked extraction of private relationship episodes."""

import json

import pytest

from vanta.models.base import GenerationResult
from vanta.relationships.extraction import (
    extract_relationship_candidate,
    may_contain_relationship_event,
)


class FakeProvider:
    name = "fake"
    model = "test-model"

    def __init__(self, payload):
        self.payload = payload

    async def generate(self, request):
        return GenerationResult(
            text=json.dumps(self.payload, ensure_ascii=False),
            provider=self.name,
            model=self.model,
        )


@pytest.mark.asyncio
async def test_relationship_extractor_accepts_exact_user_evidence():
    provider = FakeProvider(
        {
            "signal": "conflict",
            "event_description": "Собеседник прямо сообщил, что шутка его задела.",
            "evidence_text": "Мне было обидно.",
            "evidence_actor": "user",
            "observed_user_response": "Мне было обидно.",
            "vanta_interpretation": "Возможно, шутка перешла личную границу.",
            "interpretation_confidence": "moderate",
            "unresolved": True,
        }
    )

    candidate = await extract_relationship_candidate(
        provider,
        user_message="Мне было обидно.",
        assistant_message="Я не хотела тебя задеть.",
    )

    assert candidate is not None
    assert candidate.signal.value == "conflict"
    assert candidate.evidence_text == "Мне было обидно."


@pytest.mark.asyncio
async def test_relationship_extractor_rejects_non_verbatim_evidence():
    provider = FakeProvider(
        {
            "signal": "conflict",
            "event_description": "Возникло недопонимание.",
            "evidence_text": "Пользователь сильно расстроился.",
            "evidence_actor": "user",
            "observed_user_response": None,
            "vanta_interpretation": "Причина неизвестна.",
            "interpretation_confidence": "low",
            "unresolved": True,
        }
    )

    candidate = await extract_relationship_candidate(
        provider,
        user_message="Мне неприятно.",
        assistant_message="Я поняла.",
    )

    assert candidate is None


@pytest.mark.asyncio
async def test_relationship_extractor_ignores_ordinary_conversation():
    provider = FakeProvider({"signal": None})

    candidate = await extract_relationship_candidate(
        provider,
        user_message="Какая погода сегодня?",
        assistant_message="Не знаю, но можем проверить.",
    )

    assert candidate is None


def test_relationship_extraction_is_gated_by_relationship_signals():
    assert may_contain_relationship_event("Мне было обидно.", "Я понимаю.")
    assert may_contain_relationship_event("Спасибо, мне приятно.", "Рада помочь.")
    assert not may_contain_relationship_event("Сколько будет два плюс два?", "Четыре.")
