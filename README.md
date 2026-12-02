# VANTA-BOT

VANTA is an evolving AI character designed for Telegram. The project focuses on persistent identity, changing internal state, user-specific relationships, structured memory, and bounded initiative.

VANTA is a fictional character experience powered by AI models and software. The project does not claim that the underlying model is conscious or literally alive.

## Project status

Early implementation stage. Product vision and system architecture are documented. The repository includes Python package scaffolding, validated environment configuration, Telegram command and text handlers, a configurable user allowlist, a provider-neutral model contract, and a Gemini adapter.

The Gemini adapter is implemented but has not yet been verified with a live API key. The first Character Core layer is implemented: stable identity instructions, a separate versioned dynamic state, and bounded per-turn context assembly. An initial Relationship Engine domain layer is also implemented: per-user relationship episodes, separate observed behavior and VANTA interpretations, revisable interpretations, and ownership checks. It deliberately has no numeric trust score; apologies do not automatically erase conflicts. An initial async SQLite layer now creates the core tables at application startup. Conversations are isolated by Telegram user even inside the same group chat, and relationship profiles/episodes can be persisted and loaded with authenticated owner checks. The Telegram flow now persists each accepted incoming message before generation and stores the assistant reply after Telegram accepts it for delivery. Ordinary text messages are passed to Gemini; non-text attachments are recorded as attachment events (including captions where present), with an honest notice that attachment understanding is not implemented yet. On each text turn, the bot reloads the latest bounded history from SQLite and supplies it to Character Core; the same user-scoped relationship profile is loaded and its bounded summary is supplied to the request. Conversation reads and writes verify the authenticated Telegram user and chat scope, including separate histories for different users in one group. A missing Gemini API key does not prevent startup or inbound-message persistence; the bot returns a clear setup response instead. The schema bootstraps with SQLAlchemy create_all; create_all does not migrate an existing database, so formal migrations, backup/restore, duplicate-update recovery, and production hardening remain future work. Tests have been added for message persistence, chronological reload, history limits, and cross-user isolation, but have not yet been executed in this environment.

## Technology

- Python 3.12+
- aiogram 3
- Pydantic Settings
- Official Google Gen AI Python SDK (google-genai)
- SQLite with SQLAlchemy async persistence

## Model layer

The application talks to models through the vendor-neutral `LLMProvider` contract in `src/vanta/models/base.py`. The Gemini SDK is isolated in `src/vanta/models/gemini.py`. Character logic and memory should depend on the neutral contract, never directly on Google SDK types.

Gemini is currently the only configured provider. The model name is configurable through `GEMINI_MODEL`.

## Documentation

- Product vision: docs/PRODUCT_VISION.md
- System architecture: docs/ARCHITECTURE.md

## Local setup

1. Install Python 3.12 or newer.
2. Create and activate a virtual environment.
3. Install the project and development dependencies:

       python -m pip install -e ".[dev]"

4. Copy .env.example to .env.
5. Add your Telegram bot token and Gemini API key to .env. Keep this file private and never commit it.
6. Optionally set ALLOWED_TELEGRAM_USER_IDS to comma-separated numeric Telegram user IDs. If empty, the bot has no user allowlist.
7. Run the package from the repository root:

       python -m vanta.main

The bot responds to /start and /help, handles ordinary text messages through the Gemini provider when GEMINI_API_KEY is configured, and records non-text Telegram attachments as events. Incoming and delivered assistant messages are stored in the configured SQLite database.

## Configuration

See .env.example for the available environment variables. Proactive messages are disabled by default.

## Security

- Never commit .env, Telegram bot tokens, model API keys, database files, or private user data.
- Do not enable proactive messaging until explicit opt-in, frequency limits, quiet hours, and a kill switch are implemented.
- Keep user memories isolated by Telegram user identity.

## Development

Run tests with:

       pytest

Run lint checks with:

       ruff check .

See docs/ARCHITECTURE.md for component boundaries and the staged delivery plan.