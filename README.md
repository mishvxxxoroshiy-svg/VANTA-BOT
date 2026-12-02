# VANTA-BOT

VANTA is an evolving AI character designed for Telegram. The project focuses on persistent identity, changing internal state, user-specific relationships, structured memory, and bounded initiative.

VANTA is a fictional character experience powered by AI models and software. The project does not claim that the underlying model is conscious or literally alive.

## Project status

Early foundation stage. Product vision, initial architecture, repository hygiene, validated configuration, Python package skeleton, and first configuration tests are in place. Telegram interaction, model integration, persistent memory, and scheduler are not implemented yet.

## Technology

- Python 3.12+
- aiogram 3
- Pydantic Settings
- SQLite planned for initial persistence
- Gemini planned as the first model provider behind a provider-neutral interface

## Documentation

- Product vision: docs/PRODUCT_VISION.md
- System architecture: docs/ARCHITECTURE.md

## Local setup

1. Install Python 3.12 or newer.
2. Create and activate a virtual environment.
3. Install the project and development dependencies:

       python -m pip install -e ".[dev]"

4. Copy .env.example to .env.
5. Add your Telegram bot token to .env. Keep this file private and never commit it.
6. Run the package from the repository root:

       python -m vanta.main

At this early stage the entry point validates configuration and starts Telegram polling; message handlers and AI responses are not implemented yet.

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