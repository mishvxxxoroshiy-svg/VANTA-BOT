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

`FieldCipher` is implemented and tested as the cryptographic primitive. It
fails closed when key configuration is absent, binds encryption to caller
supplied owner/record context, detects tampering, and supports old-key reads
while new writes use the active key.

The SQLAlchemy message, memory, relationship, and embedding repositories have
not yet been migrated to ciphertext columns. Existing stored rows remain
plaintext until a separately tested schema/backfill rollout is completed.
Do not claim private-field encryption is active in production yet.
