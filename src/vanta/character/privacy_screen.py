"""Conservative pre-screening before a conversation can influence shared VANTA development.

This is a safety gate, not an anonymizer. If a turn looks personal, identifying,
sensitive, or ambiguous, it is excluded from shared reflection entirely.
"""

import re

_PRIVATE_CONTEXT_PATTERNS = (
    re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)"),
    re.compile(r"(?i)\b(?:my name is|i am called|my address|i live at|my phone|my email|"
               r"my password|my account number|my card number)\b"),
    re.compile(r"(?i)\b(?:i|me|my|mine|we|our|ours|myself|ourselves)\b"),
    re.compile(r"(?i)\b(?:я|мне|меня|мой|моя|моё|мои|мы|наш|наша|наши|"
               r"сам|сама|у меня|мне пришлось|со мной)\b"),
    re.compile(r"(?i)\b(?:health|medical|diagnosis|medication|pregnan|therapy|"
               r"salary|income|debt|bank|credit card|passport|national id|"
               r"адрес|телефон|почт[аы]|парол[ьи]|паспорт|иин|ибан|карта|"
               r"зарплат|доход|долг|кредит|болезн|диагноз|лекарств|лечение|"
               r"беремен|терапи|судим|арест|уголовн)\w*\b"),
    re.compile(r"(?i)\b(?:my (?:wife|husband|girlfriend|boyfriend|child|son|daughter|"
               r"mother|father|friend)|моя (?:девушка|жена|мать|мама|подруга)|"
               r"мой (?:парень|муж|отец|папа|друг|сын)|"
               r"девушк[аеи]|жен[аые]|муж[аья]|реб[её]нок|сын|доч[ьери]|"
               r"мам[аые]|пап[аые]|подруг[аеи]|друг[аеи])\b"),
    re.compile(r"(?i)\b(?:born on|date of birth|dob|родил(?:ся|ась)|дата рождения|"
               r"родился в|родилась в|мой день рождения)\b"),
    re.compile(r"(?i)\b(?:password|secret key|api key|access token|"
               r"пароль|секретный ключ|токен доступа|ключ доступа)\b"),
)

_NAME_INTRODUCERS = re.compile(
    r"(?i)\b(?:my name is|меня зовут|его зовут|её зовут|ее зовут|"
    r"познакомился с|познакомилась с|работаю в|живу в)\s+[А-ЯЁA-Z][\w-]+"
)


def safe_for_shared_reflection(user_message: str, assistant_message: str) -> bool:
    """Return True only for turns with no obvious personal or identifying signals.

    False means skip shared reflection; it does not mean the turn is unsafe for
    ordinary private conversation processing.
    """
    combined = f"{user_message}\n{assistant_message}".strip()
    if not combined:
        return False
    if _NAME_INTRODUCERS.search(combined):
        return False
    return not any(pattern.search(combined) for pattern in _PRIVATE_CONTEXT_PATTERNS)
