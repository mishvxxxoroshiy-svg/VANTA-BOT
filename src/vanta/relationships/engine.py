"""Deterministic operations for user-isolated relationship histories."""

from datetime import datetime

from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipEpisode,
    RelationshipProfile,
    RelationshipSignal,
    utc_now,
)


class RelationshipEngine:
    """Update one explicitly supplied profile; never infer a numeric relationship score."""

    def create_profile(self, telegram_user_id: str) -> RelationshipProfile:
        return RelationshipProfile(telegram_user_id=telegram_user_id)

    @staticmethod
    def _assert_owner(profile: RelationshipProfile, telegram_user_id: str) -> None:
        if profile.telegram_user_id != telegram_user_id:
            raise PermissionError("Relationship profile does not belong to this user.")

    def record_episode(
        self,
        profile: RelationshipProfile,
        *,
        telegram_user_id: str,
        signal: RelationshipSignal,
        event_description: str,
        observed_user_response: str | None = None,
        evidence_text: str | None = None,
        evidence_actor: str | None = None,
        source_message_id: int | None = None,
        vanta_interpretation: str | None = None,
        interpretation_confidence: InterpretationConfidence = InterpretationConfidence.UNKNOWN,
        unresolved: bool = False,
        occurred_at: datetime | None = None,
    ) -> RelationshipProfile:
        """Append an event; an apology is recorded, never treated as automatic forgiveness."""
        self._assert_owner(profile, telegram_user_id)
        episode = RelationshipEpisode(
            signal=signal,
            event_description=event_description,
            observed_user_response=observed_user_response,
            evidence_text=evidence_text,
            evidence_actor=evidence_actor,
            source_message_id=source_message_id,
            vanta_interpretation=vanta_interpretation,
            interpretation_confidence=interpretation_confidence,
            unresolved=unresolved,
            occurred_at=occurred_at or utc_now(),
        )
        updated = profile.model_copy(deep=True)
        updated.episodes.append(episode)
        updated.updated_at = utc_now()
        return updated

    def revise_interpretation(
        self,
        profile: RelationshipProfile,
        *,
        telegram_user_id: str,
        episode_id: str,
        interpretation: str | None,
        confidence: InterpretationConfidence,
        revision_note: str,
    ) -> RelationshipProfile:
        """Revise VANTA's reading of an event without rewriting what was observed."""
        self._assert_owner(profile, telegram_user_id)
        updated = profile.model_copy(deep=True)
        for index, episode in enumerate(updated.episodes):
            if episode.episode_id == episode_id:
                updated.episodes[index] = episode.model_copy(
                    update={
                        "vanta_interpretation": interpretation,
                        "interpretation_confidence": confidence,
                        "revision_note": revision_note,
                    }
                )
                updated.updated_at = utc_now()
                return updated
        raise KeyError(f"Unknown relationship episode: {episode_id}")

    def build_context_summary(
        self,
        profile: RelationshipProfile,
        *,
        telegram_user_id: str,
        max_episodes: int = 12,
    ) -> str:
        """Build a bounded summary only for the profile's owner."""
        self._assert_owner(profile, telegram_user_id)
        if max_episodes < 0:
            raise ValueError("max_episodes must be non-negative")

        lines = [
            (
                "Это история отношений с конкретным пользователем. "
                "Не превращай её в числовую оценку доверия."
            ),
            (
                "Отделяй наблюдаемые события от интерпретаций VANTA. "
                "Интерпретации могут быть ошибочными и иметь разную степень уверенности."
            ),
            (
                "Извинение или примирение не стирает автоматически прошлые события "
                "и не доказывает, что всё полностью восстановлено."
            ),
        ]
        if profile.relationship_summary:
            lines.append(f"Текущее резюме: {profile.relationship_summary}")
        if profile.boundaries:
            lines.append("Границы: " + "; ".join(profile.boundaries))
        if profile.communication_observations:
            lines.append(
                "Наблюдения об общении: " + "; ".join(profile.communication_observations)
            )

        selected = profile.episodes[-max_episodes:] if max_episodes else []
        for episode in selected:
            evidence = (
                f"Основание ({episode.evidence_actor}): «{episode.evidence_text}». "
                if episode.evidence_text
                else ""
            )
            lines.append(
                f"Событие [{episode.signal.value}]: {episode.event_description}. "
                f"{evidence}"
                f"Реакция пользователя (если наблюдалась): "
                f"{episode.observed_user_response or 'неизвестна'}. "
                f"Интерпретация VANTA: "
                f"{episode.vanta_interpretation or 'не сформирована'}. "
                f"Уверенность: {episode.interpretation_confidence.value}. "
                f"Неурегулировано: {'да' if episode.unresolved else 'не отмечено'}."
            )
        return "\n".join(lines)
