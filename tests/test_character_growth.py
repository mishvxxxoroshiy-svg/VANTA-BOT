from datetime import UTC, datetime
from types import SimpleNamespace

from vanta.character.growth import format_growth_report, format_learning_status
from vanta.character.state import CharacterState


def test_growth_report_shows_shared_state_and_not_private_conversations():
    state = CharacterState(
        active_interests=["астрономия"],
        unfinished_threads=["этика искусственного интеллекта"],
        recent_self_reflection="Не делать поспешных выводов.",
    )
    events = [
        SimpleNamespace(
            decision="adopt_interest",
            summary="астрономия",
            created_at=datetime(2026, 12, 2, tzinfo=UTC),
        )
    ]

    report = format_growth_report(state, events)

    assert "астрономия" in report
    assert "этика искусственного интеллекта" in report
    assert "Не делать поспешных выводов." in report
    assert "Личные переписки и отношения сюда не входят." in report
    assert "личная история посетителя" not in report


def test_growth_report_handles_empty_state():
    report = format_growth_report(CharacterState(), [])

    assert "пока только начинается" in report
    assert len(report) < 1000


def test_learning_status_is_explicit_for_both_states():
    assert "/learn_off" in format_learning_status(True)
    assert "включено" in format_learning_status(True)
    assert "/learn_on" in format_learning_status(False)
    assert "по умолчанию" in format_learning_status(False)



def test_growth_report_displays_vanta_mood_without_numeric_scores():
    state = CharacterState(
        current_mood="любопытная",
        energy="обычная",
        social_openness="сегодня хочется разговаривать",
    )

    report = format_growth_report(state, [])

    assert "моё настроение: любопытная" in report
    assert "Энергия: обычная" in report
    assert "сегодня хочется разговаривать" in report
    assert "/100" not in report
