"""Tests for the conservative shared-reflection privacy gate."""

import pytest

from vanta.character.privacy_screen import safe_for_shared_reflection


@pytest.mark.parametrize(
    ("user", "assistant"),
    [
        ("Расскажи о морских экосистемах и глубоководных источниках жизни.", "Интересная тема."),
        ("Почему возникают полярные сияния?", "Они связаны с взаимодействием солнечного ветра и магнитосферы."),
        ("What are the main theories about dark matter?", "There are several competing models."),
        ("Я однажды задумался, почему люди по-разному понимают свободу.", "Это интересный философский вопрос."),
        ("I once changed my mind after considering a counterargument.", "Changing a view after evidence is a useful intellectual habit."),
    ],
)
def test_general_topics_can_be_considered_for_shared_reflection(user, assistant):
    assert safe_for_shared_reflection(user, assistant)


@pytest.mark.parametrize(
    ("user", "assistant"),
    [
        ("Я живу в Уральске и работаю поваром.", "Поняла."),
        ("Моя девушка любит путешествовать.", "Это звучит здорово."),
        ("My name is Alex and I work in finance.", "Nice to meet you."),
        ("My phone number is +1 415 555 0134.", "Thanks."),
        ("Напиши мне на test@example.com", "Хорошо."),
        ("У меня диагноз и я принимаю лекарства.", "Понимаю."),
        ("Мой день рождения 09.06.1994.", "Запомнила."),
        ("Меня зовут Михаил.", "Приятно познакомиться."),
        ("My password is correct-horse-battery-staple.", "I will not store that."),
        ("A neighbor was diagnosed with cancer.", "That sounds difficult."),
        ("Сосед потерял работу после конфликта с начальником.", "Понимаю."),
        ("Я живу в Уральске и работаю поваром.", "Поняла."),
        ("I work as a paramedic.", "Thanks for sharing."),
    ],
)
def test_personal_or_identifying_turns_are_excluded(user, assistant):
    assert not safe_for_shared_reflection(user, assistant)


def test_private_material_in_assistant_reply_also_excludes_turn():
    assert not safe_for_shared_reflection(
        "Tell me about astronomy.",
        "As you said, your wife and child live in Almaty.",
    )


def test_empty_turn_is_not_eligible():
    assert not safe_for_shared_reflection("", "")


def test_non_sensitive_first_person_experience_can_inform_general_reflection():
    assert safe_for_shared_reflection(
        "Я однажды понял, что уверенность и правота — не одно и то же.",
        "Это полезное различие.",
    )


def test_assistant_first_person_voice_is_not_mistaken_for_user_private_data():
    assert safe_for_shared_reflection(
        "Почему возникает северное сияние?",
        "Я могу объяснить это через взаимодействие солнечного ветра и магнитосферы.",
    )
