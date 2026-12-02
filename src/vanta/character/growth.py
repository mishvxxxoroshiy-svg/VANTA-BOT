"""Human-readable public view of VANTA's shared, non-personal development."""

from collections.abc import Sequence

from vanta.character.state import CharacterState


def format_growth_report(state: CharacterState, events: Sequence[object]) -> str:
    """Render only shared character state and VANTA-owned development events."""
    lines = ["Мой дневник развития", ""]
    if state.current_mood != "не определено":
        lines.append(f"Сейчас моё настроение: {state.current_mood}")
    if state.energy != "не определено":
        lines.append(f"Энергия: {state.energy}")
    if state.social_openness != "не определено":
        lines.append(f"Общительность: {state.social_openness}")
    if any(
        value != "не определено"
        for value in (state.current_mood, state.energy, state.social_openness)
    ):
        lines.append("")

    if state.active_interests:
        lines.append("Темы, которые мне сейчас интересны:")
        lines.extend(f"• {item}" for item in state.active_interests[:12])
    else:
        lines.append("Пока у меня нет закреплённых интересов.")

    if state.dormant_interests:
        lines.extend(["", "Темы, к которым я могу вернуться:"])
        lines.extend(f"• {item}" for item in state.dormant_interests[:8])

    if state.unfinished_threads:
        lines.extend(["", "Вопросы, оставленные открытыми:"])
        lines.extend(f"• {item}" for item in state.unfinished_threads[:8])

    if state.current_focus:
        lines.extend(["", f"Сейчас я сосредоточена на: {state.current_focus}"])

    if state.recent_self_reflection:
        lines.extend(["", f"Последнее наблюдение о себе: {state.recent_self_reflection}"])

    if events:
        lines.extend(["", "Последние решения:"])
        for event in events[-8:]:
            decision = str(getattr(event, "decision", ""))
            summary = str(getattr(event, "summary", "")).strip()
            created_at = getattr(event, "created_at", None)
            date_label = created_at.strftime("%d.%m.%Y") if created_at else ""
            label = {
                "adopt_interest": "приняла интерес",
                "dormant_interest": "отложила прежний интерес",
                "defer": "оставила вопрос открытым",
                "reject": "отклонила идею",
                "reflect": "зафиксировала размышление",
                "update_state": "обновила внутреннее состояние",
            }.get(decision, "решение")
            suffix = f" · {date_label}" if date_label else ""
            if summary:
                lines.append(f"• {label}: {summary}{suffix}")
    else:
        lines.extend(["", "Моя история развития пока только начинается."])

    lines.extend(["", "Это общий дневник VANTA. Личные переписки и отношения сюда не входят."])
    report = "\n".join(lines)
    return report if len(report) <= 3900 else report[:3897].rstrip() + "..."


def format_learning_status(enabled: bool) -> str:
    """Explain the current visitor's explicit shared-learning consent."""
    if enabled:
        return (
            "Обобщённое участие в развитии моей общей личности включено. "
            "Личные архивы остаются раздельными. Отключить можно командой /learn_off. "
            "Отключение остановит будущий вклад, но не отменит уже состоявшееся развитие VANTA."
        )
    return (
        "Участие в развитии моей общей личности выключено. Это состояние по умолчанию. "
        "Включить можно командой /learn_on. Уже сформировавшаяся личность и история "
        "развития VANTA сохраняются независимо от этого переключателя."
    )
