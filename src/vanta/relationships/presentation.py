"""User-facing, private view of one VANTA relationship history."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from vanta.relationships.models import RelationshipProfile

_SIGNAL_LABELS = {
    "positive_moment": "тёплый момент",
    "conflict": "конфликт",
    "apology": "извинение",
    "boundary": "граница",
    "distance": "дистанция",
    "reconnection": "сближение",
    "milestone": "важное событие",
    "observation": "наблюдение",
}


def format_relationship_report(profile: "RelationshipProfile | None") -> str:
    """Render only the authenticated user's relationship profile."""
    if profile is None or not profile.episodes:
        return (
            "Пока у нас нет зафиксированных значимых событий. "
            "Я не буду придумывать историю наших отношений."
        )

    lines = ["История наших отношений", ""]
    if profile.relationship_summary:
        lines.extend([profile.relationship_summary, ""])

    for episode in profile.episodes[-8:]:
        label = _SIGNAL_LABELS.get(episode.signal.value, "событие")
        lines.append(f"• {label}: {episode.event_description}")
        if episode.evidence_text:
            lines.append(f"  Основание ({episode.evidence_actor}): «{episode.evidence_text}»")
        if episode.observed_user_response:
            lines.append(f"  Твоя реакция: «{episode.observed_user_response}»")
        if episode.vanta_interpretation:
            lines.append(
                f"  Моё предположение ({episode.interpretation_confidence.value}): "
                f"{episode.vanta_interpretation}"
            )
        if episode.unresolved:
            lines.append("  Для меня это событие пока остаётся неурегулированным.")
        lines.append("")

    lines.append(
        "Мои интерпретации могут быть ошибочными. Наблюдаемое событие и моя версия "
        "разделены; извинение само по себе не стирает прошлое."
    )
    report = "\n".join(lines).strip()
    return report if len(report) <= 3900 else report[:3897].rstrip() + "..."
