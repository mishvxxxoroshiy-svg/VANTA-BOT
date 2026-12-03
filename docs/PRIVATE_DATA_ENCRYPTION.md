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

The AES-256-GCM field cipher is wired into the conversation-message persistence
boundary. With a configured keyring, new message writes are encrypted before
SQL persistence; history, archive search, and message-embedding source reads
decrypt only after owner-scoped queries. Associated data binds the ciphertext
to the authenticated owner, conversation, unique message-row context, and role.
Moving a ciphertext to a different owner, conversation, row, or role fails
authentication. Legacy plaintext message rows remain readable during the staged
migration window.

Configure the deployment with `APP_ENV`, `VANTA_ENCRYPTION_KEYS`, and
`VANTA_ACTIVE_ENCRYPTION_KEY_ID`. Development can run without a keyring for
local work, but those writes are plaintext and must not contain real user data.
Production startup is deliberately blocked while any private store or derived
index remains unencrypted.

Still outstanding before production:
- episodic memory summaries, evidence, interpretations, and memory-event audit
  text;
- relationship summaries, boundaries, observations, and relationship episodes;
- message and memory embedding vectors (and any derived cache containing them);
- bounded, restartable backfill of existing plaintext records and a verified
  restore/rollback drill;
- key rotation tests against the actual repository layer.

Do not claim private-data encryption is complete or deploy VANTA in production
until every item above is implemented, tested, backfilled, and verified.


## Legacy conversation backfill

After creating and verifying both a database backup and a separate keyring backup,
configure the two VANTA keyring environment variables and run:

```bash
vanta-encrypt-legacy-messages --backup-confirmed --batch-size 250
```

The command encrypts only legacy message rows in bounded committed batches. It
prints aggregate row counts only and never logs message content. Re-running it is
idempotent: already-encrypted envelopes are skipped. This backfill covers the
conversation message table only; it does not authorize production deployment
while private memories, relationship records, and derived indexes remain pending.
