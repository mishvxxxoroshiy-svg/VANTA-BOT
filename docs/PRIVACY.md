# VANTA — Privacy and Data Handling

This document describes the current implementation, not a promise that an AI model can perfectly interpret or anonymize private content.

## What the bot stores

- Telegram user ID and basic Telegram profile fields used to route private data.
- Incoming messages and delivered VANTA replies in a user-scoped conversation archive.
- Evidence-linked episodic memories, such as explicit plans, promises, important events, and user facts.
- Private relationship episodes, including the exact source quotation, the observed event, and VANTA's separate interpretation.
- Optional vector indexes used for semantic recall.

The application scopes conversations, memories, relationship profiles, and embeddings to the authenticated Telegram user. Users in the same group chat do not share one another's private history.

## External model processing

When Gemini is configured, message text and selected conversation context are sent to Google's Gemini API to generate replies. The memory extractor may process the current user message and VANTA reply. Semantic indexing sends message or memory text to the configured Gemini embedding model.

Review the provider's current terms and data-handling policies before inviting other people to use the bot. The application does not encrypt SQLite data at rest; protect the host, Docker volume, backups, and credentials.

## Shared character development

Shared development is disabled by default for every user. /learn_on explicitly opts future text exchanges into a separate reflection step. The reflection model is instructed to retain only generalized topics or VANTA-owned reflections, not names, contact details, personal confessions, quotations, or biographical facts. Basic validation rejects common contact patterns.

These are safeguards, not a guarantee of perfect anonymization. Do not opt in if you do not want future dialogue to be considered for generalized shared development. /learn_off stops future contributions. Already incorporated generalized changes remain in VANTA's shared state.

## User controls

- /memories lists recent private episodic memories.
- /memory_forget UUID deletes one memory and its vector/audit records. Its original source message remains in the private archive.
- /relationship shows the current user's private relationship history and separates observed evidence from VANTA's interpretation.
- /forget_me explains the scope of deletion; /forget_me confirm deletes the user's private conversations, memories, relationships, search vectors, and contribution-consent setting.

Full private-data deletion does not roll back already generalized changes in VANTA's shared character state.

## Access and attachments

If ALLOWED_TELEGRAM_USER_IDS is empty, access is denied to everyone except the /my_id setup command. Configure the numeric Telegram user ID allowlist before using the bot. /my_id is available in a private chat so the operator can retrieve their own ID and add it to .env.

Non-text attachments are currently stored as event placeholders and captions. The bot does not yet analyze the actual file, image, audio, or video contents.

## Operational responsibilities

The operator is responsible for securing the server, .env, database volume, backups, and any logs. Do not commit secrets or database files. Backups should be protected to the same standard as the live database.
