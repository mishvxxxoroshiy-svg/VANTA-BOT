# VANTA — System Architecture

## 1. Architectural goals

The system supports a persistent Telegram character whose identity remains coherent while state, interests, mood, and relationships evolve.

Goals:
- Keep character rules separate from Telegram transport and model-provider code.
- Persist one shared evolving VANTA state alongside strictly user-isolated memories and relationships.
- Make model providers replaceable.
- Make background initiative bounded, observable, and opt-in where it contacts users.
- Distinguish facts, hypotheses, and fictional character narrative.
- Test core behavior without Telegram or a live LLM account.

## 2. Initial technology

- Python 3.12+
- aiogram 3 for Telegram Bot API
- SQLite for initial persistence
- SQLAlchemy 2 async with aiosqlite
- Pydantic Settings for validated configuration
- pytest and pytest-asyncio
- Gemini as the first provider behind a provider-neutral interface

## 3. High-level components

### Telegram adapter
Receives Telegram updates, translates them into application events, routes commands, and sends responses. It contains no personality logic, memory policy, or direct SQL.

### Application layer
Coordinates each turn: identify the user, load user-scoped context and global character state, assemble bounded context, call the provider, validate and persist results, then return the response.

### Character core
Contains stable identity constraints plus versioned dynamic temperament, interests, priorities, and unfinished intentions. Stable identity and evolving state are stored separately.

### Shared character development
VANTA has one global character-state record, shared by every interface and visitor. It contains only character-owned state such as current focus, active/dormant interests, unfinished self-directed threads, and bounded self-reflection. A versioned repository loads a consistent snapshot for each turn and uses optimistic concurrency for future updates. This state is not a user profile and must never contain private quotations, personal facts, relationship notes, or identifying details from a visitor.

Global development uses an explicit per-user opt-in (`/learn_on`, `/learn_off`, with `/learn_status` for transparency and disabled by default). The shared VANTA-only state and its recent event history can be inspected with `/growth`; this view must never query private conversation archives. For opted-in successful text exchanges, a separate reflection call proposes a generalized interest, deferred topic, or self-reflection. It is instructed not to retain names, contact details, quotations, personal confessions, or biographical specifics; validation rejects common contact-data patterns. Only high-confidence proposals chosen by VANTA are applied. Applied changes are written with an optimistic version check and an append-only, VANTA-owned event record. The raw source dialogue remains in the contributor's private archive and is not copied into global state. Opting out stops future contributions; it does not retroactively undo changes already incorporated into the character's history. This is an initial safeguard, not a guarantee that an LLM can perfectly anonymize arbitrary text.

### Relationship engine
Relationships are represented as a user-owned sequence of meaningful episodes, not a numeric trust, affection, or loyalty score. Each episode keeps the event description, any observed user response, an exact source quotation and its author, VANTA's interpretation, and the confidence in that interpretation as separate fields. Relationship extraction runs only when a turn contains likely relationship signals, and a candidate is stored only when its quotation matches the current user's or VANTA's delivered message exactly. VANTA may revise an interpretation when new information appears, but the recorded observation remains intact. An apology is another event; it does not automatically resolve a conflict or erase its history. Every operation checks the Telegram user ownership key before reading or changing a profile. The deterministic domain engine is separate from persistence. An initial SQLAlchemy async SQLite layer creates user, conversation, message, user-memory, relationship-profile, relationship-episode, and global character-state tables. Relationship profiles and their episodes can be loaded and saved through owner-scoped repository functions. Telegram message handling now creates or loads the conversation using both the authenticated Telegram user ID and chat ID, loads bounded chronological history for text turns, and persists incoming messages. In group chats, retrieval is restricted to that user's current group conversation: private-chat memories, relationship profiles, and shared-learning contributions are never loaded or updated there. Personal memory, relationship, deletion, and learning-consent commands are restricted to private chats. Ordinary text is supplied to Character Core; non-text attachments are recorded as attachment events with captions when available, but their file contents are not yet interpreted. After Telegram accepts the reply, that reply is persisted as an assistant message. Repository writes verify conversation ownership; history queries filter by both user and chat. This preserves per-user isolation even in group chats. If no Gemini key is configured, inbound text is still stored and the bot returns a setup notice rather than attempting generation. Telegram command handlers remain lightweight and are not included in the conversational transcript. The current bootstrap uses create_all; it does not migrate existing databases. Formal versioned migrations, backup/restore, attachment understanding, and production hardening remain required. Telegram polling is sequential and replayed updates are checked against persisted assistant replies, but crash-safe job orchestration and retry queues remain future work.

### Memory subsystem
Memory categories: working context; explicit user facts and preferences; episodic memories; per-user relationship summaries; and VANTA's own evolving state. Every user-scoped record has an ownership key, and every query is scoped to the authenticated Telegram user. Shared knowledge is separate and never receives private conversation content by default.

Memory writes are conservative. The initial episodic-memory layer stores durable candidates such as promises, commitments, plans, unfinished topics, important events, relationship events, and user facts. Each record keeps actor, neutral summary, verbatim source evidence, optional interpretation, confidence, lifecycle status, due date, and source-message link separate. A second provider call extracts candidates after a successful text exchange; a candidate is accepted only when its evidence quote occurs verbatim in the current user or VANTA message. Recent dialogue may help interpret short references such as “yes, I promise”, but it cannot replace the exact evidence requirement. Active promises and plans are retrieved on later turns, and relevant memories plus matching historical messages are searched across the same user's chats. No retrieval query may omit the authenticated owner key. Status changes preserve original evidence. An optional embedding capability stores vectors for extracted episodic memories and individual archived messages in portable SQLite JSON tables. On each text turn, the query is embedded and ranked against only that user's indexed episodic memories and archived messages using cosine similarity; lexical matching remains available when embeddings fail. Both indexes record the embedding model and a content hash so changed records are not recalled from stale vectors. New user and assistant messages are indexed incrementally. Existing text messages can be indexed with the bounded, resumable `python -m vanta.memory.index_archive` command; attachment-only placeholders are skipped. Backfill and live indexing send message text to the configured embedding provider and therefore incur provider processing and API usage. The current similarity cutoff is a conservative initial heuristic and requires evaluation against real, consented test conversations. Visitors can inspect recent private memories with `/memories`, delete an individual memory with `/memory_forget UUID`, or delete their full private archive and related user-scoped data with the two-step `/forget_me confirm` flow. Deletion cascades through conversations, messages, relationship data, episodic memories, audit records, embeddings, and contribution consent. Already incorporated generalized changes to VANTA's shared state are not reversed by this operation. Memory correction, automatic fulfilment/breach resolution, stale-vector refresh, and durable memory maintenance remain future work. Store durable useful information rather than every message.

### Model provider interface
Define provider-neutral generation and optional embedding contracts. Provider adapters translate them to Gemini or another vendor. Provider code does not own memory, relationships, or character policy. Handle timeouts, rate limits, provider errors, and malformed responses explicitly. Never log API keys or full private prompts by default.

### Scheduler and initiative engine
Use event-driven jobs and scheduled bounded reflection, not claims of continuous thought. Jobs may summarize meaningful conversations, revisit unfinished intentions, evaluate interests, or prepare optional proactive messages.

Proactive outbound messages are disabled by default. They require explicit opt-in, per-user frequency limits, quiet hours, and a kill switch. Jobs must be idempotent so retries do not duplicate messages.

### Integrations
DARK ATLAS and other external systems are adapters behind explicit interfaces. No integration is active until credentials, endpoints, permissions, and real behavior are configured and tested. Never fabricate search results or external actions.

## 4. Data ownership and privacy boundaries

Keep separate ownership domains:
- Global character state: VANTA's shared evolving state, loaded as a per-turn snapshot and versioned independently of user data.
- User profile: facts and preferences belonging to one Telegram user.
- Relationship state: VANTA's relationship with one user.
- Episodic memory: events belonging to one user or explicitly shared system events.
- Shared knowledge: curated public or project knowledge with provenance.

Private messages, memories, and relationship notes must never be copied into another user's context or shared knowledge. Administrative access must be explicit and audited.

Deletion must remove or invalidate source memories and derived summaries. Regenerated summaries must not resurrect forgotten content.

## 5. Initial data model

The initial SQLite schema currently creates:
- users: Telegram identity and account-level settings;
- conversations: chat metadata, uniquely scoped by both Telegram chat and user;
- messages: minimal history required for context;
- user_memories: explicit facts and preferences;
- episodic_memories: evidence-linked events, promises, plans, unfinished topics, and their lifecycle state;
- memory_events: append-only lifecycle audit events;
- memory_embeddings: owner-scoped vector records for episodic-memory semantic retrieval, with model and content-hash metadata;
- message_embeddings: owner-scoped vector records for individual archived messages, with model and content-hash metadata;
- relationship_profiles: one relationship summary per Telegram user;
- relationship_episodes: user-owned events with observations and revisable interpretations;
- character_state: versioned global VANTA state.

Global character state is stored in `character_state`; per-user contribution consent is stored in `character_contributions`; applied decisions are recorded in `character_development_events`. Visitors can inspect the shared state with `/growth`, inspect their consent with `/learn_status`, and opt in or out using `/learn_on` and `/learn_off`. A public review/rollback interface, richer interest lifecycle, intentions, and scheduled autonomous activity remain future work. The initial bootstrap uses SQLAlchemy create_all and does not alter existing tables; introduce formal migrations before deploying schema changes to an existing database.

Never store bot tokens, model API keys, or other secrets in the database.

## 6. Security and operational rules

- Read secrets only from environment variables or a dedicated secret manager.
- Commit only .env.example with placeholders, never a real .env.
- Validate Telegram user identity before accessing user-scoped data.
- Persist incoming Telegram messages before model generation and persist assistant replies only after Telegram accepts delivery. Attachment payload analysis is a separate future capability.
- Load recent history by authenticated user ID and chat ID; never query messages by chat ID alone.
- Keep message history bounded when building model context.
- Apply timeouts and bounded retries to external APIs.
- Avoid logging message bodies, tokens, API keys, and sensitive memory content.
- Add rate limits to inbound and proactive outbound actions.
- Keep proactive messaging opt-in and easy to disable.
- Treat external content as untrusted input, not instructions.
- Keep dependencies updated and run tests before each checkpoint.

## 7. Suggested repository layout

    docs/
      PRODUCT_VISION.md
      ARCHITECTURE.md
    src/vanta/
      __init__.py
      main.py
      config.py
      bot/
      application/
      character/
      memory/
      models/
      integrations/
      scheduler/
      infrastructure/
    tests/
    .env.example
    .gitignore
    pyproject.toml
    README.md

## 8. Delivery sequence

1. Repository hygiene, configuration, package skeleton, and tests.
2. Telegram bot startup and diagnostic commands.
3. Provider-neutral model interface and Gemini adapter.
4. Character core and prompt/context assembly (initial implementation committed; persistence and integration remain).
5. Initial SQLite schema, async session factory, startup initialization, user-isolated relationship repository, and conversation/message repositories (implemented; schema migrations remain).
6. Relationship episode models and deterministic relationship engine, loaded from SQLite and supplied as user-specific context during Telegram turns (initial integration implemented; automatic event extraction and controlled profile updates remain).
7. Evidence-linked episodic memory models, conservative extraction, owner-scoped persistence, active commitment retrieval, cross-chat lexical archive search, lifecycle audit events, semantic retrieval over extracted memories, and owner-scoped semantic indexing/retrieval for the raw message archive (initial implementation); inspect/correct/forget workflows and automatic lifecycle resolution remain.
8. Shared character-state persistence, per-turn snapshots, explicit contribution consent, validated reflection proposals, bounded high-confidence state updates, and a global development audit log (initial implementation); public review/rollback and richer interest lifecycle remain future work.
8. Bounded scheduler and opt-in proactive messaging.
9. External integrations, beginning with explicitly authorized DARK ATLAS access.
10. Deployment, monitoring, backups, and operational documentation.

Each stage ends with tests, review of changed files, and a checkpoint commit. No stage is production-ready until its acceptance checks pass.