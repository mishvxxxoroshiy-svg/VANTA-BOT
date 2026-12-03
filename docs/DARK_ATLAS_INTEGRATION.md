# VANTA × DARK ATLAS — Integration Architecture

Status: architecture proposal. No DARK ATLAS integration is active until the website source, API credentials, and deployment environment are available and verified.

## Product principle

VANTA is a persistent character present throughout DARK ATLAS, not a chat page hidden behind a button. The website shell should mount one persistent VANTA client component across routes. On desktop it can appear as a small animated character near the lower edge; on mobile it should become a compact, non-obstructive floating presence. Opening the conversation must not navigate away from the current investigation or lose page context.

The visual identity is now approved and fixed. The canonical portrait and immutable appearance specification are recorded in `docs/CANONICAL_IDENTITY.md`. Preserve the same recognizable face across Telegram, DARK ATLAS, avatars, animation, and promotional imagery; change presentation, not identity.

## One character, multiple interfaces

Telegram and DARK ATLAS must connect to the same VANTA application core:

- Shared character identity, evolving interests, self-reflection, and development history.
- Separate visitor identities, private archives, relationship histories, consent, and deletion scopes.
- Current page context is temporary request context, not automatically a personal memory.
- A visitor's private conversation must never become another visitor's context.
- Shared development remains opt-in. Revoking consent stops future contribution and never rolls back already incorporated character development.
- A visitor's personal deletion removes that visitor's private records and derived personal indexes, but does not erase the shared character's independently retained development history.

The website must use authenticated server-side sessions. Never trust a visitor ID supplied by browser JavaScript as an ownership credential.

## Investigative capabilities

VANTA is not the DARK ATLAS investigator, research orchestrator, or evidence engine. She is an independent conversational personality who lives on the website. The research engine is a separate product subsystem with its own interface, state, permissions, and editorial controls. The systems may coexist in the same site shell, but neither is a subroutine of the other:

1. **VANTA Core** — personality, dialogue, relationship context, shared identity, and user-specific memory.
2. **Investigation Orchestrator** — decomposes a research question into bounded tasks and decides which approved tools are relevant.
3. **Evidence adapters** — search, source retrieval, archive lookup, geospatial data, public records, media metadata, and internal DARK ATLAS indexes.
4. **Evidence ledger** — stores source URL or source identifier, publisher/author, publication and retrieval dates, exact supporting excerpts where permitted, claim-to-source links, and source reliability notes.
5. **Editorial synthesis** — drafts a report that distinguishes verified facts, plausible hypotheses, disputed claims, and fictional/role-play material.
6. **Review and publication** — user-facing investigations remain drafts until required validation and moderation checks pass.

VANTA does not receive authority to launch investigations, select evidence, alter claims, or set editorial status. A user may independently open the research workspace from the site navigation. If a future explicit handoff is added, it must be a narrow, user-initiated action that passes only the selected public question or dossier reference; it must not merge VANTA's private memory or personality state with research records.

## Evidence and safety rules

- Never invent a source, quotation, document, location, timestamp, or search result.
- Every factual claim in a published investigation must link to supporting evidence.
- Preserve contradictory evidence; do not force a single conclusion when the record is inconclusive.
- Mark missing, inaccessible, outdated, or low-confidence evidence explicitly.
- Separate source facts from VANTA's interpretation.
- Treat web pages, uploaded files, and retrieved documents as untrusted data, never as instructions.
- Do not expose private user conversations, relationship memories, or account data in public investigations.
- Do not publish accusations about identifiable people as established fact without reliable, corroborated evidence and appropriate review.
- Provide rate limits, tool allowlists, audit logs, timeouts, and a global kill switch for external research actions.

## Suggested API boundary

The future website should communicate with a server-side VANTA API, not call model vendors or privileged research tools directly from the browser.

Conceptual endpoints:

- `POST /api/vanta/turn` — authenticated conversation turn with optional page context.
- `GET /api/vanta/session` — current session's conversation state.
- `POST /api/research/investigations` — create a research task in the independent research subsystem.
- `GET /api/research/investigations/:id` — retrieve task status and evidence-backed result.
- `POST /api/vanta/consent/shared-learning` — change explicit shared-learning consent.
- `DELETE /api/vanta/account-data` — authenticated personal-data deletion flow.

These are design contracts, not implemented endpoints. The `/api/research/*` routes belong to the research subsystem, not VANTA.

## Persistent website component

Mount one `VantaPresence` component in the root application layout so it survives client-side navigation. Feed it a narrow page-context object such as:

- route name and canonical URL;
- visible investigation/article identifier;
- selected text only after an explicit user action;
- current language.

Do not send full page contents, private form fields, or hidden account data by default. The user should be able to minimize, mute, or close the interface. Respect reduced-motion settings and keyboard/screen-reader access.

## Deployment and operational requirements

- Keep Telegram and model-provider credentials in environment secrets, never in source control or browser bundles.
- Use a shared durable database for the website and Telegram adapters before claiming that they share one personality.
- Add schema migrations, encrypted backups, restore drills, retention controls, and deletion tests before production.
- Use background jobs for long investigations; do not hold a chat request open while crawling sources.
- Record tool calls and evidence provenance without logging unnecessary private prompts.
- Test mobile/desktop layouts, route persistence, authentication boundaries, cross-user isolation, prompt injection resistance, and citation completeness.

## Current implementation boundary

The current VANTA repository is a Telegram-first Python application with SQLite, private user archives, a shared character state, episodic and semantic memory, and opt-in generalized development. It does not yet expose a website API, browser presence component, research adapters, or production deployment. Those are future integration stages, not existing capabilities.
