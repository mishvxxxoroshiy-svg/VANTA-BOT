"""Conservative pre-screening before a conversation can influence shared VANTA development.

This is a safety gate, not an anonymizer. If a turn looks personal, identifying,
sensitive, or ambiguous, it is excluded from shared reflection entirely.
"""

import re

_SHARED_RISK_PATTERNS = (
    re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)"),
    re.compile(r"(?i)\b(?:my name is|i am called|my address|i live at|my phone|my email|"
               r"my password|my account number|my card number)\b"),
    re.compile(r"(?i)\b(?:health|medical|diagnosis|medication|pregnan|therapy|cancer|tumou?r|hiv|aids|depress|anxiety|addiction|suicid|"
               r"salary|income|debt|bank account|credit card|passport|national id|"
               r"адрес|телефон|почт[аы]|парол[ьи]|паспорт|иин|ибан|банковская карта|"
               r"зарплат|доход|долг|кредит|болезн|диагноз|лекарств|лечение|рак|онколог|депресси|тревожн|зависимост|суицид|"
               r"беремен|терапи|судим|арест|уголовн)\w*\b"),
    re.compile(r"(?i)\b(?:(?:my|your|his|her|their) (?:wife|husband|girlfriend|boyfriend|child|son|daughter|"
               r"mother|father|friend)|моя (?:девушка|жена|мать|мама|подруга)|"
               r"мой (?:парень|муж|отец|папа|друг|сын)|"
               r"(?:твоя|его|её|ее|их) (?:девушка|жена|муж|реб[её]нок|сын|дочь|мать|отец)|"
               r"colleague|coworker|boss|neighbor|roommate|friend|"
               r"коллег[аеи]|начальник|сосед[а-яё]*|знаком(?:ый|ая|ые)|сослуживец|работодатель|"
               r"девушк[аеи]|жен[аые]|муж[аья]|реб[её]нок|сын|доч[ьери]|"
               r"мам[аые]|пап[аые]|подруг[аеи]|друг[аеи])\b"),
    re.compile(r"(?i)\b(?:born on|date of birth|dob|родил(?:ся|ась)|дата рождения|"
               r"родился в|родилась в|мой день рождения)\b"),
    re.compile(r"(?i)\b(?:password|secret key|api key|access token|"
               r"пароль|секретный ключ|токен доступа|ключ доступа)\b"),
)

_PERSONAL_CONTEXT_PATTERNS = (
    re.compile(r"(?i)\b(?:i live in|i work at|i work as|i study at|my job|my workplace|"
               r"my family|my partner|my child|my home|my address)\b"),
    re.compile(r"(?i)\b(?:я живу|я работаю|я учусь|живу в|работаю в|учусь в|"
               r"моя работа|моя семья|мой дом|моя квартира)\b"),
)

_NAME_INTRODUCERS = re.compile(
    r"(?i)\b(?:my name is|меня зовут|его зовут|её зовут|ее зовут|"
    r"познакомился с|познакомилась с|работаю в|живу в)\s+[А-ЯЁA-Z][\w-]+"
)


def safe_for_shared_reflection(user_message: str, assistant_message: str) -> bool:
    """Return True only for turns with no obvious personal or identifying signals.

    First-person wording alone is not treated as identifying data: a non-sensitive
    reflection or experience may yield a generalized lesson. Explicit life-context,
    relationship, contact, financial, health, legal, and identifying signals remain
    excluded. Assistant first-person wording is allowed unless it echoes private data.
    """
    user_text = user_message.strip()
    assistant_text = assistant_message.strip()
    if not user_text or not assistant_text:
        return False
    if _NAME_INTRODUCERS.search(user_text):
        return False
    if any(pattern.search(user_text) for pattern in _PERSONAL_CONTEXT_PATTERNS):
        return False
    combined = f"{user_text}\n{assistant_text}"
    return not any(pattern.search(combined) for pattern in _SHARED_RISK_PATTERNS)
