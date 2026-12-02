from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipEpisode,
    RelationshipProfile,
    RelationshipSignal,
)
from vanta.relationships.presentation import format_relationship_report


def test_relationship_report_separates_evidence_and_interpretation():
    profile = RelationshipProfile(
        telegram_user_id="101",
        episodes=[
            RelationshipEpisode(
                signal=RelationshipSignal.CONFLICT,
                event_description="Шутка задела собеседника.",
                evidence_text="Мне было обидно.",
                evidence_actor="user",
                observed_user_response="Мне было обидно.",
                vanta_interpretation="Возможно, была задета личная граница.",
                interpretation_confidence=InterpretationConfidence.LOW,
                unresolved=True,
            )
        ],
    )

    report = format_relationship_report(profile)

    assert "Основание (user)" in report
    assert "Твоя реакция" in report
    assert "Моё предположение (low)" in report
    assert "остаётся неурегулированным" in report
    assert "могут быть ошибочными" in report


def test_relationship_report_does_not_invent_an_empty_history():
    assert "не буду придумывать" in format_relationship_report(None)
