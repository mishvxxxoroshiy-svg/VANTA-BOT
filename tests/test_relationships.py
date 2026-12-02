"""Tests for VANTA's user-scoped relationship engine."""

import json

import pytest

from vanta.relationships import (
    InterpretationConfidence,
    RelationshipEngine,
    RelationshipSignal,
)


def test_relationship_has_no_numeric_trust_score() -> None:
    profile = RelationshipEngine().create_profile("user-1")
    payload = json.loads(profile.snapshot())

    assert "trust" not in payload
    assert "trust_score" not in payload
    assert payload["telegram_user_id"] == "user-1"


def test_event_separates_observation_from_interpretation() -> None:
    engine = RelationshipEngine()
    profile = engine.create_profile("user-1")
    updated = engine.record_episode(
        profile,
        telegram_user_id="user-1",
        signal=RelationshipSignal.CONFLICT,
        event_description="VANTA пошутила на личную тему.",
        observed_user_response="Пользователь замолчал и завершил разговор.",
        vanta_interpretation="Возможно, шутка задела его.",
        interpretation_confidence=InterpretationConfidence.LOW,
        unresolved=True,
    )

    episode = updated.episodes[0]
    assert episode.event_description.startswith("VANTA")
    assert episode.observed_user_response.startswith("Пользователь")
    assert episode.interpretation_confidence is InterpretationConfidence.LOW
    assert profile.episodes == []


def test_apology_does_not_erase_conflict_or_assume_forgiveness() -> None:
    engine = RelationshipEngine()
    profile = engine.create_profile("user-1")
    profile = engine.record_episode(
        profile,
        telegram_user_id="user-1",
        signal=RelationshipSignal.CONFLICT,
        event_description="Шутка была воспринята болезненно.",
        unresolved=True,
    )
    profile = engine.record_episode(
        profile,
        telegram_user_id="user-1",
        signal=RelationshipSignal.APOLOGY,
        event_description="VANTA извинилась.",
    )

    assert [item.signal for item in profile.episodes] == [
        RelationshipSignal.CONFLICT,
        RelationshipSignal.APOLOGY,
    ]
    assert profile.episodes[0].unresolved is True
    summary = engine.build_context_summary(profile, telegram_user_id="user-1")
    assert "не стирает автоматически" in summary


def test_interpretation_can_change_without_changing_observed_event() -> None:
    engine = RelationshipEngine()
    profile = engine.create_profile("user-1")
    profile = engine.record_episode(
        profile,
        telegram_user_id="user-1",
        signal=RelationshipSignal.OBSERVATION,
        event_description="Пользователь перестал отвечать после шутки.",
        observed_user_response="Разговор закончился.",
        vanta_interpretation="Он мог обидеться.",
        interpretation_confidence=InterpretationConfidence.LOW,
    )
    episode = profile.episodes[0]

    revised = engine.revise_interpretation(
        profile,
        telegram_user_id="user-1",
        episode_id=episode.episode_id,
        interpretation="Причина неизвестна; возможно, он просто был занят.",
        confidence=InterpretationConfidence.UNKNOWN,
        revision_note="Позже выяснилось, что у пользователя была срочная работа.",
    )

    assert revised.episodes[0].observed_user_response == "Разговор закончился."
    assert revised.episodes[0].vanta_interpretation.startswith("Причина неизвестна")
    assert revised.episodes[0].revision_note.startswith("Позже")


def test_profile_cannot_be_read_or_changed_for_another_user() -> None:
    engine = RelationshipEngine()
    profile = engine.create_profile("user-A")

    with pytest.raises(PermissionError):
        engine.build_context_summary(profile, telegram_user_id="user-B")

    with pytest.raises(PermissionError):
        engine.record_episode(
            profile,
            telegram_user_id="user-B",
            signal=RelationshipSignal.POSITIVE_MOMENT,
            event_description="This must not be attached to another user.",
        )


def test_unknown_episode_id_is_rejected() -> None:
    engine = RelationshipEngine()
    profile = engine.create_profile("user-1")

    with pytest.raises(KeyError):
        engine.revise_interpretation(
            profile,
            telegram_user_id="user-1",
            episode_id="missing",
            interpretation=None,
            confidence=InterpretationConfidence.UNKNOWN,
            revision_note="No matching event.",
        )
