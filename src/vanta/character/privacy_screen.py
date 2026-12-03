"""Privacy gate for opted-in, generalized VANTA character reflection.

This is a conservative pre-screen, not an anonymizer or a guarantee of anonymity.
"""

import re

_SHARED_RISK_PATTERNS = (
    re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)"),
    re.compile(
        r"(?i)\b(?:my name is|i am called|my address|i live at|my phone|my email|"
        r"my password|my account number|my card number|"
        r"меня зовут|мой адрес|мой телефон|моя почта|мой пароль)\b"
    ),
    re.compile(
        r"(?i)\b(?:health|medical|diagnosis|medication|pregnan|therapy|cancer|tumou?r|"
        r"hiv|aids|depress|anxiety|addiction|suicid|salary|income|debt|bank account|"
        r"credit card|passport|national id|"
        r"адрес|телефон|почт[аы]|парол[ьи]|паспорт|иин|ибан|банковская карта|"
        r"зарплат|доход|долг|кредит|болезн|диагноз|лекарств|лечение|рак|онколог|"
        r"депресси|тревожн|зависимост|суицид|беремен|терапи|судим|арест|уголовн)\w*\b"
    ),
    # Third-party anecdotes are not treated as anonymous emotional-learning material.
    re.compile(
        r"(?i)\b(?:colleague|coworker|boss|neighbor|roommate|friend|"
        r"коллег[аеи]|начальник|сосед[а-яё]*|знаком(?:ый|ая|ые)|сослуживец|работодатель)\b"
    ),
    re.compile(
        r"(?i)\b(?:born on|date of birth|dob|родил(?:ся|ась)|дата рождения|"
        r"родился в|родилась в|мой день рождения)\b"
    ),
    re.compile(
        r"\b(?:в|из|около|рядом с|at|in|from|near)\s+[А-ЯЁA-Z][\w-]+"
    ),
    re.compile(
        r"(?i)\b(?:password|secret key|api key|access token|"
        r"пароль|секретный ключ|токен доступа|ключ доступа)\b"
    ),
)

_PERSONAL_CONTEXT_PATTERNS = (
    re.compile(
        r"(?i)\b(?:i live in|i work at|i work as|i study at|my job|my workplace|"
        r"my child|my home|my address|я живу|я работаю|я учусь|живу в|"
        r"работаю в|учусь в|моя работа|мой дом|моя квартира)\b"
    ),
)

_LOCATION_DISCLOSURE = re.compile(
    r"(?i)\\b(?:из|я из|from|based in|i live in|lives in|at|near|в городе|в районе)"
    r"\\s+[А-ЯЁA-Z][\\w-]+"
)

_ASSISTANT_PRIVATE_ECHO = re.compile(
    r"(?i)\\b(?:your wife|your husband|your girlfriend|your boyfriend|your child|"
    r"your son|your daughter|your mother|your father|твоя девушка|твоя жена|"
    r"твой муж|твой парень|твой ребёнок|твой ребенок|твоя семья|"
    r"you live in|your partner lives in|ты живёшь в|ты живешь в|"
    r"твоя девушка живёт в|твоя девушка живет в)\\s*(?:[А-ЯЁA-Z][\\w-]+)?\\b"
)

_NAME_INTRODUCERS = re.compile(
    r"(?i)\b(?:my name is|i am called|меня зовут|его зовут|её зовут|ее зовут|"
    r"познакомился с|познакомилась с|работаю в|живу в|живет в|живёт в|lives in|works at)"
    r"\s+[А-ЯЁA-Z][\w-]+"
)


def safe_for_shared_reflection(user_message: str, assistant_message: str) -> bool:
    """Allow opted-in first-person emotional experience, not identifying/sensitive data.

    The caller must enforce explicit account consent. This gate is not anonymization:
    the development proposal must independently contain only a generalized pattern.
    Third-party anecdotes, identifying details, and sensitive categories remain excluded.
    """
    user_text = user_message.strip()
    assistant_text = assistant_message.strip()
    if not user_text or not assistant_text:
        return False
    if _NAME_INTRODUCERS.search(user_text) or _LOCATION_DISCLOSURE.search(user_text):
        return False
    if _ASSISTANT_PRIVATE_ECHO.search(assistant_text):
        return False
    if any(pattern.search(user_text) for pattern in _PERSONAL_CONTEXT_PATTERNS):
        return False
    combined = f"{user_text}\n{assistant_text}"
    return not any(pattern.search(combined) for pattern in _SHARED_RISK_PATTERNS)
