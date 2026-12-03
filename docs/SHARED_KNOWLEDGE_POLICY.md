# VANTA — Shared Knowledge and Personality Evolution

Status: approved product rule; implementation target.

## The central distinction

VANTA is one shared evolving character, not one independent character per account. Every interface and every account loads the same current global personality snapshot. User-specific memory and relationships remain separate.

A conversation can contribute to VANTA's development without becoming a public transcript. The system must distinguish four different stores:

| Domain | What belongs there | Who can retrieve it |
|---|---|---|
| Private memory | Personal facts, messages, commitments, relationship episodes | Only the owning account and authorized private services |
| General platform knowledge | Verified, de-identified, reusable facts and concepts | Approved platform retrieval services |
| Shared character experience | VANTA-owned generalized topics, discoveries, questions and reflections | VANTA core |
| Shared personality | Evolving interests, temperament tendencies, conversational habits and current focus | VANTA core, consistently across all users |

Do not collapse these into one vector index or one generic memory table.

## Contribution pipeline

1. **Consent gate** — future contribution is considered only when the account explicitly opted in. Default is off.
2. **Candidate extraction** — propose a concise candidate, not a transcript summary.
3. **Privacy classification** — detect personal facts, sensitive information, secrets, contact details, identifying combinations, relationship narratives and unique anecdotes. Reject uncertain candidates.
4. **De-identification** — remove source identity, quotes, chronology and unnecessary context. Do not rely on simple name removal as anonymization.
5. **Type classification** — determine whether the candidate is platform knowledge, character experience, or neither.
6. **Evidence and quality review** — check factual claims against independent trustworthy sources where factual correctness matters. Distinguish observation, opinion, hypothesis and fact.
7. **Relevance and novelty** — check whether the candidate is useful, non-duplicative and appropriate for the destination store.
8. **Acceptance** — persist only the minimized approved representation with provenance, confidence, policy version and review state.
9. **Character reflection** — VANTA may decide whether an accepted experience changes an interest, focus, conversational habit or self-reflection. A factual knowledge item does not automatically change personality.
10. **Audit** — append an immutable development event. Keep contributor linkage, if needed for consent audit, in a separately protected record with no public retrieval path.

A contributor's identity must never be revealed in responses. VANTA should not say "a user told me", name a contributor, or disclose that an item originated in a private conversation.

## Consent, account loss, and deletion

- Consent is off by default and can be withdrawn at any time.
- Withdrawal prevents future candidates from that account; it does not rewind accepted character development.
- Account deletion removes private archives, private memories, relationship state, pending candidates, and source-to-candidate linkage where retention is not legally required.
- Valid accepted generalized knowledge and VANTA-owned development history remain.
- Creating a new account does not create a new VANTA or reset the shared personality.
- A deletion workflow must not regenerate deleted private content from a summary or embedding.

## What is not allowed

- Copying a raw message or exact quotation into global knowledge.
- Promoting private confessions, personal histories, relationship events, medical/financial details, credentials, contact data, or identifying combinations.
- Treating consent as a blanket waiver for every sentence.
- Allowing the LLM to self-certify that its own anonymization is safe.
- Using private user memory as evidence in a public investigation.
- Silently rewriting the immutable history of VANTA's personality.

## Suggested data separation

- `private_contribution_candidates`: owner-scoped, short-lived, encrypted, pending/rejected/accepted status; raw input reference is private.
- `shared_knowledge_items`: generalized fact/concept, provenance, independent citations, confidence, review state, policy version, content hash.
- `shared_character_experiences`: VANTA-owned generalizations and reflections; no contributor ID or source transcript.
- `character_state`: one global current snapshot with optimistic versioning.
- `character_development_events`: append-only accepted changes with before/after version and concise VANTA-owned reason.
- `contribution_audit_links`: separately protected minimal audit linkage; never available to normal model retrieval.

The exact schema may evolve, but ownership and retrieval boundaries are mandatory.

## Acceptance tests

- Two accounts retrieve the same global character version while retrieving different private context.
- An opted-out account creates no shared candidate.
- An opted-in personal story is rejected or quarantined, not generalized by guesswork.
- A safe generalized concept can be accepted without retaining the author, quote, or private source text.
- Public and other-user retrieval cannot infer who contributed a knowledge item.
- Deleting the source account removes private data and pending candidates but preserves accepted VANTA-owned development.
- Re-registering after deletion returns the same global VANTA identity and current personality.
- Shared knowledge claims require provenance; personality opinions are never presented as verified facts.
- Shared character development cannot modify evidence status in DARK ATLAS.

## Runtime pre-screening already present

The Telegram message handler now checks both sides of a turn with
`safe_for_shared_reflection` before calling the shared development engine.
It conservatively excludes first-person user narratives, name introductions,
contact details, dates/numeric identifiers, residence/workplace/occupation disclosures, sensitive health/financial/legal
terms, and personal or third-party relationship anecdotes. It also scans the
assistant reply for echoed identifiers or sensitive details. Ordinary assistant
first-person phrasing is not itself treated as private user data.

This is a deliberately conservative first gate, not a complete anonymizer or
sensitive-data classifier. First-person phrasing by itself is not disqualifying: a
non-sensitive experience may inform a generalized character reflection, but the
proposal validator must remove the story and retain only a VANTA-owned insight. A passing turn is only eligible for the existing
VANTA reflection proposal; it is not automatically accepted into general
platform knowledge. The LLM proposal validator and confidence threshold remain
additional gates. Production shared-knowledge review still needs independent
source verification and a human/privacy review path for uncertain candidates.


## Emotional understanding and consented character learning

VANTA may analyze a person's emotions in the current private conversation to answer
with empathy and nuance. This immediate conversational understanding is not the same
as permission to change the shared character.

When (and only when) the account has explicitly enabled `/learn_on`, a non-sensitive
first-person emotional experience may be sent to the shared-development reflection
step. The model must extract only a broad, tentative human pattern or response
principle. It must not retain the event, relationship details, names, places, dates,
quotes, chronology, or a description that could identify the speaker. The proposal
validator and pre-screen remain separate gates; model-generated abstraction is not
self-certifying anonymization.

Examples of acceptable generalized learning:
- "Irritation can sometimes mask hurt or a sense of rejection."
- "People may need acknowledgment before they can consider advice."
- "Conflicting feelings can coexist after a meaningful change."

Examples that must never enter shared character state:
- "A user's girlfriend left them in a named city."
- "A person with a particular job and family situation felt abandoned."
- A direct quote, timeline, unique anecdote, diagnosis, contact detail, or inferred
  identity.

If consent is off, VANTA can still understand and respond to the current emotional
message, but no shared reflection request is made. The private conversation and
per-user memories remain separate from the shared character. VANTA must express
uncertainty about inferred emotions and never diagnose a person.
