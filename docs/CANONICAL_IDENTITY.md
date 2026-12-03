# VANTA — Canonical Identity & Visual Reference

Status: approved canonical specification, 2026-12-03.

## Canonical face — do not redesign

The portrait approved by the product owner on 2026-12-03 is the canonical face reference for VANTA. Future illustrations, avatars, animations, video frames, and promotional artwork must preserve the same recognizable face. Styling, camera angle, lighting, clothing, expression, and setting may change; facial identity must not.

Reference portrait: the approved image generated in the 2026-12-03 design conversation.
Reference image SHA-256: `c02507cc93ca2196df7bc98af388767fed700aa3b07feaa189b1e6d425943234`.
The original image file is retained in that conversation's generated assets; this hash is an integrity identifier, not a claim that the binary is committed to this repository.

### Fixed visible characteristics

- Apparent age: approximately 23–25.
- Face: softly oval, defined and expressive cheekbones, balanced natural proportions.
- Eyes: expressive hazel-brown, with warm golden tones; clear iris definition.
- Hair: long light ash-blonde / dark blonde, dimensional subtle highlights, naturally tousled and slightly imperfect.
- Skin: fair-to-light with a natural warm undertone.
- Makeup: restrained, nearly imperceptible, natural.
- Expression: calm, self-possessed, observant; can vary without changing facial identity.
- Overall impression: contemporary, approachable, intelligent, quietly confident; not a generic glossy virtual-assistant avatar.

### Visual invariants

1. Preserve the same face and recognizable facial proportions.
2. Preserve the hazel-brown/golden eye identity.
3. Preserve the light ash-blonde highlighted hair identity.
4. Do not silently replace the face with a different generated woman.
5. When image-reference conditioning is available, always use the approved portrait as the primary identity reference.
6. If the reference asset is unavailable, do not invent a replacement face; use a neutral symbol or ask for the canonical asset to be reattached.

## One VANTA, shared across interfaces

Telegram and DARK ATLAS are two interfaces to one character core, not separate personalities. There is one shared, versioned character state and one append-only development history. A newly registered visitor and a returning visitor encounter the same current VANTA, even if their private relationship histories differ.

## Four strictly separated information domains

### 1. Private user memory
Conversation archives, personal facts, preferences, promises, relationship episodes, and user-specific interpretations. Owned by one account, never visible to another user, never promoted verbatim into common knowledge.

### 2. General platform knowledge
De-identified, generalized knowledge that may be useful beyond the original conversation. It requires explicit contribution consent, privacy screening, provenance and confidence metadata, validation, and a review gate. The system must reject or quarantine personal narratives, unique identifying combinations, secrets, sensitive data, and information whose removal of context would be misleading. It must never say or imply that a particular user supplied a fact.

### 3. Shared character experience
VANTA-owned generalized learning: topics she encountered, questions she found worth exploring, distinctions she learned, and reflections she chose to retain. It can influence future responses and interests without carrying a contributor's identity or private story. Keep an append-only history of accepted development events.

### 4. Shared personality
One global evolving personality state: temperament tendencies, interests, conversational habits, current focus, dormant interests, values and self-reflections. It is not a copy of any user's profile. It evolves from validated shared character experience and VANTA's own bounded reflection. Account deletion, account recreation, or withdrawal of future contribution must not reset or fork it.

## Consent and permanence

- Shared learning is off by default and must be explicitly enabled by each contributor.
- Turning consent off stops future contributions; it does not roll back already incorporated character development.
- Deleting an account removes that account's private data and pending contribution candidates, but not valid, already generalized character development.
- No raw private transcript, exact quotation, private relationship episode, or personal identifier may enter shared character state or platform knowledge.
- Preserve the ability to audit why a generalized change was accepted without exposing the contributor.
- Treat irreversible personality development as append-only history with forward corrections, not destructive rewrites or user-triggered resets.

## Safety distinction

A user's permission to contribute does not make every sentence safe to share. Consent is necessary but not sufficient. The system must make a second, independent decision about whether a candidate is genuinely generalizable and non-identifying. Uncertain candidates are discarded or sent to a privacy review queue; they are never guessed into public knowledge.

## Engineering acceptance criteria

- One global character snapshot is loaded for every conversation turn, regardless of interface.
- Private context is loaded only for the authenticated owner.
- Shared knowledge retrieval never queries private archives.
- Shared-learning candidates are transformed and screened before persistence.
- Candidate provenance is stored privately and access-controlled; public-facing output never identifies the contributor.
- Deleting a user cannot delete or roll back accepted shared character events.
- Tests cover cross-user leakage, consent withdrawal, account deletion, re-registration, and prevention of raw-message promotion.
