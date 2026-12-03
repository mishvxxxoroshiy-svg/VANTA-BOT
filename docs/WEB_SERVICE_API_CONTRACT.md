# VANTA web service boundary

Status: integration contract; no public web chat API is enabled yet.

## Ownership and separation

VANTA is an independent character service. DARK ATLAS is the authenticated website
and research platform. The website may provide an authenticated transport to VANTA,
but it must not become the owner of VANTA's private conversation store or character
state.

- VANTA owns private messages, personal memories, relationship context, emotional
  continuity, character state, and encryption keys.
- DARK ATLAS owns website accounts, sessions, roles, investigations, sources,
  research branches, and public community content.
- The research engine must never receive VANTA message history, memory records,
  relationship profiles, or private prompts.
- VANTA must never treat research content as personal memory or shared emotional
  learning without a separate, explicit policy.

## Identity flow

1. A visitor signs in to DARK ATLAS. The browser receives only the website session.
2. The authenticated website backend creates a short-lived, single-use Telegram
   link challenge. Only a token digest is stored by the website database.
3. The visitor opens the bot deep link and confirms the link in a private Telegram
   chat. The bot verifies the challenge through the dedicated bot-side operation.
4. The website backend records the Telegram identity in its own identity system and
   sends a signed server-to-server link event to VANTA.
5. VANTA stores a unique mapping from website account UUID to Telegram owner ID.
   The mapping is private operational data, not character memory.
6. The browser never supplies or chooses a Telegram ID. VANTA derives the owner
   from the verified website account assertion and its own mapping.

A link must be unique in both directions: one website account maps to at most one
Telegram identity, and one Telegram identity maps to at most one website account.
Unlinking must revoke the mapping without deleting the Telegram-owned archive unless
the user separately requests deletion.

## Server-to-server authentication

The browser must never receive the VANTA service secret. DARK ATLAS's backend
authenticates to VANTA using a dedicated service identity and a signed request.

The signed envelope must bind:
- HTTP method and canonical request path;
- issued-at timestamp with a short acceptance window;
- cryptographically random nonce;
- SHA-256 digest of the exact request body;
- authenticated website account UUID and a narrowly scoped service audience.

VANTA verifies the signature in constant time, checks timestamp skew, validates the
audience and scope, and atomically consumes the nonce in durable storage. A process
local nonce cache is insufficient for multi-instance production. Secrets are
independent per environment and must be rotated without exposing them to the client.

The authenticated account UUID is an assertion from the trusted backend, not a
browser-supplied field. VANTA resolves it to its internal owner ID before reading or
writing any private data. Every repository operation remains owner-scoped.

## Initial API surface

- `POST /internal/identity-links`: accept a signed link or unlink event from the
  website backend; enforce uniqueness and idempotency.
- `POST /v1/conversations/{id}/messages`: send one user message and return VANTA's
  response; conversation ownership is resolved server-side.
- `GET /v1/memories`: list only the authenticated owner's memories.
- `DELETE /v1/memories/{id}`: delete one owner-scoped memory and its derived index.
- `DELETE /v1/account-data`: begin an explicit, confirmed deletion workflow for
  the owner's VANTA archive.

The first web release should not expose internal character-state mutation, global
development controls, arbitrary Telegram IDs, raw database queries, or research
engine tools.

## Privacy and observability

- Do not put message bodies, prompts, memory text, relationship text, or model output
  in DARK ATLAS logs, analytics, error trackers, or audit metadata.
- Log only request IDs, authenticated account IDs where permitted, endpoint names,
  latency, status, and aggregate token/cost metadata.
- Apply rate limits by website account and service identity.
- Reject cross-origin browser calls; the website backend is the only public caller.
- Keep CSRF protection on website session routes. Service authentication is not a
  replacement for browser session protection.
- A failed signature, replayed nonce, unknown mapping, or owner mismatch fails closed.

## Release gates

The web chat remains disabled until all of these exist and pass integration tests:

1. DARK ATLAS has a PostgreSQL runtime and durable account sessions.
2. Telegram linking is live end-to-end and the bot identity is verified.
3. VANTA has a durable, unique website-account mapping and unlink lifecycle.
4. The signed service assertion and durable replay protection are implemented.
5. VANTA's private database encryption and legacy backfill have passed a restore
   and key-rotation drill.
6. Tests prove that two website accounts cannot read, search, mutate, or delete one
   another's messages, memories, relationships, or embeddings.
7. Tests prove that DARK ATLAS research APIs never receive VANTA private content.

This document defines the boundary, not a deployed API. Until the release gates pass,
the Telegram bot remains the only active VANTA conversation interface.
