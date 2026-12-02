# VANTA-BOT

VANTA is an evolving AI character designed for Telegram. The project focuses on persistent identity, changing internal state, user-specific relationships, structured memory, and bounded initiative.

VANTA is a fictional character experience powered by AI models and software. The project does not claim that the underlying model is conscious or literally alive.

## Project status

Early implementation stage. Product vision and system architecture are documented. The repository includes Python package scaffolding, validated environment configuration, Telegram command and text handlers, a configurable user allowlist, a provider-neutral model contract, and a Gemini adapter.

The Gemini adapter is implemented but has not yet been verified with a live API key. The first Character Core layer is implemented: stable identity instructions, a separate versioned dynamic state, and bounded per-turn context assembly. The Relationship Engine stores per-user relationship episodes with separate observed behavior, exact source evidence, and VANTA interpretations; high-signal turns use a conservative extractor that stores an episode only when its quote exactly matches a current message. The private /relationship command shows evidence separately from interpretation. It deliberately has no numeric trust score; apologies do not automatically erase conflicts. An initial async SQLite layer now creates the core tables at application startup. Conversations are isolated by Telegram user even inside the same group chat, and relationship profiles/episodes can be persisted and loaded with authenticated owner checks. The Telegram flow persists incoming messages and delivered replies in SQLite. On each turn, it loads the recent chat history, searches the authenticated user's archive across their own Telegram chats, retrieves relevant episodic memories and active commitments, and supplies those records as evidence to Character Core. A conservative second model call extracts durable candidates from each successful text exchange; only candidates whose evidence is an exact quote from the user or VANTA message are stored. Memories distinguish actor, event summary, source quote, interpretation, confidence, and lifecycle status. Promises and plans remain active until explicitly updated; they are not silently marked fulfilled. Non-text attachments are recorded as events but their contents are not yet interpreted. Conversation reads and writes verify the authenticated Telegram user and chat scope, including separate histories for different users in one group. A missing Gemini API key does not prevent startup or inbound-message persistence; the bot returns a clear setup response instead. The schema bootstraps with SQLAlchemy create_all and an idempotent SQLite compatibility step for known legacy columns; this is not yet a general migration framework. The current recall layer also stores Gemini text embeddings for extracted episodic memories and ranks them by cosine similarity, while retaining lexical retrieval as a fallback. Semantic indexing covers extracted episodic memories and individual text messages in the private archive. New user and assistant messages are indexed incrementally when embedding support is available; historical messages can be indexed in bounded, resumable pages with `python -m vanta.memory.index_archive`. Archive vectors are owner-scoped, model-tagged, and checked against message-content hashes before recall. Attachment-only placeholders are skipped. The backfill sends message text to the configured embedding provider and can incur API usage. Formal versioned migrations, attachment understanding, automatic commitment resolution, and production hardening remain future work. A SQLite online backup/restore utility is included and unit-tested, but a live restore drill and scheduled off-host backups still need to be completed. VANTA now has one shared, versioned character state loaded for every conversation. Its initial autonomous development cycle is opt-in per visitor: `/learn_on` allows future conversations to contribute generalized ideas, and `/learn_off` disables future contributions. The reflection engine can adopt or let an interest become dormant, defer a topic, reject an idea, update a self-reflection, or change VANTA's own qualitative mood, energy, social openness, and focus. Only generalized state changes and a VANTA-owned audit event are stored; private source conversations remain in each visitor's own archive. Common contact details, first-person personal-story markers, direct quotations, and URLs are rejected by proposal validation, but LLM anonymization is not infallible. Automated tests cover persistence, evidence validation, archive retrieval, consent, and development decisions.

## Technology

- Python 3.12+
- aiogram 3
- Pydantic Settings
- Official Google Gen AI Python SDK (google-genai)
- SQLite with SQLAlchemy async persistence

## Model layer

The application talks to models through the vendor-neutral `LLMProvider` contract in `src/vanta/models/base.py`. The Gemini SDK is isolated in `src/vanta/models/gemini.py`. Character logic and memory should depend on the neutral contract, never directly on Google SDK types.

Gemini is currently the only configured provider. The generation model is configurable through `GEMINI_MODEL`; semantic recall uses `GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-001`). The embedding capability is optional and provider-neutral at the application boundary. Gemini generation uses a low thinking level for responsive chat, a bounded 45-second request timeout, and rejects responses that finish with a truncation or other non-normal finish reason.

## Documentation

- Product vision: docs/PRODUCT_VISION.md
- System architecture: docs/ARCHITECTURE.md
- Privacy and data handling: docs/PRIVACY.md

## Local setup

1. Install Python 3.12 or newer.
2. Create and activate a virtual environment.
3. Install the project and development dependencies:

       python -m pip install -e ".[dev]"

4. Copy .env.example to .env.
5. Add your Telegram bot token and Gemini API key to .env. Keep this file private and never commit it.
6. Set ALLOWED_TELEGRAM_USER_IDS to your numeric Telegram user ID. An empty allowlist denies normal access to everyone except the private-chat /my_id setup command. Use /my_id in a private chat to find your ID, then add it to .env before starting normal conversations.
7. Run the package from the repository root:

       python -m vanta.main

The bot responds to /start and /help, exposes /my_id to show the caller's own Telegram ID for allowlist setup, /growth for the shared VANTA development diary, /relationship for the current visitor's private relationship history, /learn_status for each visitor's consent state, /memories and /memory_forget for private memory controls, and /forget_me confirm for full private-data deletion, sends long replies as multiple Telegram-safe messages, handles ordinary text messages through Gemini when GEMINI_API_KEY is configured, records non-text Telegram attachments as events, and stores evidence-linked episodic memories extracted from successful text exchanges. Shared character development is disabled by default for every visitor; a visitor must explicitly use /learn_on to allow generalized reflection on future conversations, and can use /learn_off at any time. Archive and memory retrieval are scoped to the authenticated Telegram user. Personal memories, relationship history, and shared-learning consent controls are available only in private chats; group conversations use only that user's history in the current group chat and never retrieve private-chat memories or relationship context. Extracted episodic memories and archived messages can be retrieved through semantic vector similarity as well as lexical matches; when embeddings are unavailable, lexical retrieval remains active.


## Docker deployment

1. Copy .env.example to .env and set TELEGRAM_BOT_TOKEN and GEMINI_API_KEY.
2. Set ALLOWED_TELEGRAM_USER_IDS to your numeric Telegram user ID. If this value is empty, access is denied to everyone except the private-chat /my_id setup command.
3. Start the service:

       docker compose up -d --build

4. Inspect logs:

       docker compose logs -f vanta

5. Stop the service without deleting its database:

       docker compose down

The Compose deployment stores SQLite data in a named Docker volume. Running docker compose down -v deletes that volume and permanently deletes the bot database; do not use it unless you intend to erase the stored data. Keep .env outside version control.

## Database backup and restore

Create a consistent SQLite backup from a running Docker deployment:

    docker compose exec vanta python -m vanta.infrastructure.backup --destination /app/data/backups

The utility uses SQLite's online backup API, checks database integrity, writes the backup atomically, and restricts the backup file permissions. Copy a backup out of the Docker volume with:

    docker cp vanta-bot:/app/data/backups/vanta-YYYYMMDDTHHMMSSZ.sqlite3 ./backups/

To restore a backup, stop the bot first and copy the file back into the persistent volume:

    docker compose exec vanta mkdir -p /app/data/backups
    docker compose stop vanta
    mkdir -p backups
    docker cp ./backups/vanta-YYYYMMDDTHHMMSSZ.sqlite3 vanta-bot:/app/data/backups/restore.sqlite3
    docker compose run --rm --entrypoint python vanta -m vanta.infrastructure.backup --restore /app/data/backups/restore.sqlite3
    docker compose up -d vanta

The restore utility preserves a safety copy of the current database before replacing it. Never restore over a database that is actively being used by the bot.

## Semantic archive backfill

After configuring `.env` with the Gemini API key and database URL, the existing text archive can be indexed with:

       python -m vanta.memory.index_archive

The command processes messages in small pages, saves each successful vector immediately, and can be safely run again after interruption. Already indexed messages are skipped. It sends stored message text to the configured embedding model and may incur API usage; run it only when you want semantic search across the historical archive. New messages are indexed incrementally while the bot runs.


### Privacy and memory controls

- /memories lists the latest memories saved for the current Telegram account.
- /memory_forget UUID removes one memory and its vector/audit records; the original source message remains in the private chat archive.
- /forget_me first explains the scope; /forget_me confirm deletes that user's private conversations, memories, relationships, search vectors, and consent setting.
- Already generalized changes to VANTA's shared character state are not rolled back by private-data deletion. The bot states this before confirmation.

## Configuration

See .env.example for the available environment variables. Proactive messages are disabled by default.

## Security

- Never commit .env, Telegram bot tokens, model API keys, database files, or private user data.
- Do not enable proactive messaging until explicit opt-in, frequency limits, quiet hours, and a kill switch are implemented.
- Keep user memories isolated by Telegram user identity. Memory text sent to the configured embedding provider is processed by that provider's API; configure provider access and data handling accordingly.

## Development

Run tests with:

       pytest

Run lint checks with:

       ruff check .

See docs/ARCHITECTURE.md for component boundaries and the staged delivery plan.