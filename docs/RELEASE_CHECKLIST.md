# VANTA release readiness checklist

This checklist separates code-level readiness from a live deployment that requires operator credentials and a running host.

## Before first launch

- [ ] Create a Telegram bot with BotFather and keep the token private.
- [ ] Create a Gemini API key and review the provider's current data-handling terms.
- [ ] Copy .env.example to .env; set TELEGRAM_BOT_TOKEN and GEMINI_API_KEY.
- [ ] Set ALLOWED_TELEGRAM_USER_IDS to the intended Telegram account IDs. Use /my_id to obtain an account's own ID after the bot is reachable.
- [ ] Keep .env, SQLite files, backups, and logs out of Git.
- [ ] Choose a host with persistent storage and protect the Docker volume.

## First-run smoke test

- [ ] Start with docker compose up -d --build.
- [ ] Confirm the container remains running with docker compose ps.
- [ ] Inspect startup logs with docker compose logs --tail=100 vanta.
- [ ] In a private Telegram chat, verify /start, /help, /my_id, and an ordinary text exchange.
- [ ] Verify /memories, /relationship, and /growth return sensible empty-state or current-state output.
- [ ] Verify /learn_status is off by default; test /learn_on and /learn_off.
- [ ] Verify /memory_forget UUID only deletes a memory owned by the caller.
- [ ] Verify /forget_me explains scope and /forget_me confirm deletes only the caller's private data.
- [ ] In a group chat, verify private memories and relationship history are never loaded or displayed and personal commands are refused.
- [ ] Replay a Telegram update in staging and verify it does not create a duplicate VANTA response.
- [ ] Restart the container and verify the SQLite data remains available.

## Operations

- [ ] Configure a protected, tested backup schedule using python -m vanta.infrastructure.backup --destination /app/data/backups.
- [ ] Copy backups outside the Docker volume; a backup stored only beside the live database is not disaster recovery.
- [ ] Test restore_sqlite_database against a separate target database before relying on the backup process.
- [ ] Stop the VANTA container before restoring the live database; never replace the active SQLite file while the bot is running.
- [ ] Monitor container restarts, Telegram polling errors, and Gemini API errors.
- [ ] Review API usage and costs before enabling shared learning for multiple users.
- [ ] Keep proactive messaging disabled until explicit opt-in, frequency caps, quiet hours, and a kill switch exist.
- [ ] Re-run the GitHub Actions quality workflow after every release candidate.

## Current boundary

A green CI run verifies the code at the exact commit tested. It does not verify real Telegram credentials, Gemini access, network reliability, deployment storage, backups, or live behavior. Those require the smoke test above on the selected host.
