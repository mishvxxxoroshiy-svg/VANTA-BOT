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

The AES-256-GCM `FieldCipher` primitive is implemented. The database session now
accepts a configured cipher, and the conversation repository encrypts new message
content before persistence. Message reads, archive search, reply recovery, memory
source verification, and message-embedding retrieval decrypt through an
owner-, conversation-, and unique-record-bound associated-data context. Legacy plaintext messages
remain readable during the staged migration; they are not silently represented as
already encrypted.

The runtime accepts `APP_ENV`, `VANTA_ENCRYPTION_KEYS`, and
`VANTA_ACTIVE_ENCRYPTION_KEY_ID`. In development, an absent keyring produces a
warning and preserves the existing local workflow. Production startup is
intentionally blocked until episodic memories, relationship profiles/episodes,
memory-event evidence, derived embedding indexes, and a verified legacy-data
backfill are complete. This prevents a partially encrypted installation from
being mistaken for a secure production deployment.

The current implementation does **not** yet encrypt every private table. Do not
claim full private-data-at-rest encryption or deploy production until the remaining
repositories and backfill are completed and tested. Encryption keys remain
external to the database and must be backed up separately.
