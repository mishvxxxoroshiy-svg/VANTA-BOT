# VANTA private-field encryption contract

Private conversation, episodic memory, relationship, and account-linked text must
be encrypted before persistence. Encryption is authenticated AES-256-GCM with a
random 96-bit nonce and associated data binding ciphertext to its owner and
record purpose. Moving a ciphertext between users or columns must make
authentication fail.

## Key configuration

Set these deployment secrets:

- `VANTA_ENCRYPTION_KEYS`: JSON object mapping key IDs to URL-safe base64
  strings containing exactly 32 random bytes each.
- `VANTA_ACTIVE_ENCRYPTION_KEY_ID`: key ID used for all new writes.

Keep old key IDs in the keyring while data encrypted under them remains. To
rotate, add a new key, switch the active ID, re-encrypt existing records in
bounded batches, verify counts and authentication, then retire the old key only
after a restore drill proves it is no longer needed.

Generate key material offline with a cryptographically secure random generator.
Never commit keys, put them in the database, expose them to the browser, or log
them. Back up the keyring separately from the database.

## Current implementation boundary

The AES-256-GCM `FieldCipher` primitive is injected through SQLAlchemy sessions.
New conversation messages are encrypted before persistence with associated data
bound to owner, conversation, unique message context, and role. Message reads,
archive search, reply recovery, memory source verification, and message-embedding
retrieval decrypt at the repository boundary.

New Telegram username and first-name profile fields, episodic-memory summaries,
verbatim evidence, interpretations, lifecycle notes/evidence, relationship
summaries, communication observations, boundaries, and relationship-episode
descriptions/evidence/interpretations are also encrypted before persistence. Their owner and stable record/field identity are included in
associated data. Repository reads decrypt these fields only after owner-scoped
queries. Legacy plaintext records remain readable during the staged migration.

The runtime accepts `APP_ENV`, `VANTA_ENCRYPTION_KEYS`, and
`VANTA_ACTIVE_ENCRYPTION_KEY_ID`. In development, an absent keyring produces a
warning and preserves the existing local workflow. New message and memory embedding vectors and their content digests are encrypted
before persistence as JSON/text envelopes. Production startup remains intentionally
blocked because legacy backfills and a verified restore/rollback drill are not yet
complete; older plaintext indexes may still exist.
This prevents a partially encrypted installation from being mistaken for a
secure production deployment.

The current implementation does **not** yet encrypt every private or derived
store. Do not claim full private-data-at-rest encryption or deploy production
until all legacy messages, account display fields, memories, relationships, and
embedding indexes have been backfilled, Telegram identifiers have an approved
database-level protection and retention design, and restore/rotation drills are
completed and tested. Encryption keys remain external to the database.


## Legacy conversation backfill

After creating and verifying both a database backup and a separate keyring backup,
configure the two VANTA keyring environment variables and run:

```bash
vanta-encrypt-legacy-private-data --backup-confirmed --batch-size 250
```

The command encrypts legacy messages, episodic memories and lifecycle evidence,
relationship profiles and episodes, Telegram username/first-name profile fields,
and message/memory embedding vectors and digests in bounded committed pages. It prints aggregate row counts only and never
logs private content. Re-running it is idempotent: already-encrypted envelopes
are skipped. Create and verify backups before running it; production remains
blocked until a full audit and restore/rollback drill succeeds.


## Remaining release gate

Field encryption now covers message text, episodic-memory text, memory-event
notes/evidence, relationship profile/episode text, Telegram username/first-name
profile fields, and derived embedding vectors/digests. The backfill command covers
those same private tables in bounded, idempotent pages.

The following still require explicit protection before production:
- Telegram user/chat identifiers, protected by database-level encryption,
  least-privilege access, and a documented retention policy;
- a completed backfill audit with row counts and authentication checks;
- a verified backup restore and key-rotation drill.

The application deliberately refuses `APP_ENV=production` until these gates are
completed. The presence of an AES key alone is not sufficient to enable production.
