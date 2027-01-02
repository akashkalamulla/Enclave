# 12 · Glossary

| Term | Meaning in Enclave |
| --- | --- |
| **AAD (associated data)** | Extra bytes authenticated (not encrypted) by AES-GCM. For chunks: file id ‖ chunk index ‖ is-last flag, so chunks can't be swapped, reordered or cut off |
| **AES-256-GCM** | The authenticated cipher used for chunks, names, history and server-side envelope encryption |
| **AES-KW** | AES key wrap, used to wrap file keys with the file-wrapping key |
| **Account code** | A short id for a storage account: **G1, G2, G3…** (Google Drive), **M1…** (MEGA). In the UI a star means a primary account, and a dashed outline means a free account |
| **Alert** | What Enclave tells the owner about an entry of the audit log. It is saved together with the entry, and goes out over every channel that is on (D38) |
| **Argon2id** | A memory-hard password hashing and key derivation function. Browser: passphrase → KEK (256 MiB, 3 passes). Server: owner password and recovery code hashes, share password verifiers |
| **Audit log** | The append-only, hash-chained list of every security-relevant event (`audit_event`) |
| **Chain verified** | `POST /audit/verify` recomputed every hash, found no break and no gap, and the last entry is the one in `audit_head` |
| **Chain head** | The newest entry of the audit log. Its number and hash also stand in `audit_head`, so nobody can take away the last entries unseen |
| **Chunk** | 4 MiB of ciphertext (nonce + ciphertext + tag): the unit the browser encrypts and uploads |
| **Crypto worker** | The dedicated Web Worker that holds every key and does all encryption; the only place keys exist |
| **Crypto-shredding** | Destroying a file's wrapped key so any remaining ciphertext (e.g. in a provider's trash) can never be decrypted |
| **`dev` and `production`** | The two lasting branches. `dev` has finished features, and the owner tests them there. `production` gets only what the owner tested and said yes to (D32) |
| **Device approval** | Step 2 of sign-in: a new browser shows a 2-digit number, and the owner taps the same number among 3 on the trusted phone within 2 minutes |
| **Download limit (MEGA)** | MEGA's transfer quota on free accounts; when hit, the account is marked "downloads paused" and reads use other pieces |
| **`drive.file` scope** | A Google OAuth permission that only lets Enclave see files it created in that Drive |
| **E2EE** | End-to-end encrypted: encrypted in the owner's browser and decrypted only in a browser holding the key |
| **Envelope encryption** | Each secret gets its own random data key; data keys are wrapped by one master key held outside the database |
| **Erasure coding (2-of-3)** | Making 3 pieces from a segment, chunk by chunk, so any 2 rebuild it (`zfec`), at 1.5× overhead |
| **File key** | A random 256-bit key unique to each file, stored only wrapped |
| **File-wrapping key** | Derived from the vault key with HKDF; wraps every file key |
| **Folder rule / storage rule** | The choice where files live: the normal way, leave one side out, or one chosen primary account (with or without a backup). A folder or a single file can have its own; folders inside follow it unless they set their own |
| **Gate (build)** | The test that must pass before the next build phase starts |
| **Gate checks (sign-in)** | Checks before any credential is read: is this address locked (D39), from feature 7 on also banned, and later the country and Tor |
| **HKDF** | A key derivation function used to derive purpose-specific working keys from the vault key |
| **Joint entry** | One entry in the audit log for the tries of very many addresses together: at once, then at most one an hour (D39) |
| **KEK (key-encryption key)** | Derived from the passphrase with Argon2id; unwraps the vault key |
| **Label** | What an account is used for: *storage pool* or *primary account* (the column `role`) |
| **Limit for the whole account** | 10 wrong codes with the right password in 24 hours, from all addresses together. Then codes from the app are refused for a while, also the right ones. A recovery code still works (D39) |
| **Live line** | The WebSocket from the server to an open page. It only sends: "there is an alert", "lock", "you are signed out" |
| **Layout** | How a segment is cut into pieces. Layout 1 cuts every chunk into two halves and works out a third part (D29) |
| **Lock of an address (lockout)** | After 5 wrong tries nobody can sign in from this address for 15 minutes, then for 1 hour, then for 24 hours (D39). It has nothing to do with the lock of the vault |
| **Lock everywhere** | A server broadcast that makes every open browser drop its keys at once |
| **Main pool** | All connected cloud accounts together: the storage pool and the primary accounts |
| **Manifest** | Per-file record: wrapped file key, encrypted name, chunk count, segment and piece info, chunk hashes |
| **Mass-delete guard** | 50+ deletes within 10 minutes pauses deleting until a passkey confirm, and sends an alert |
| **Move job / move task** | A move job is one change or one repair. It has one move task for each file (write → verify → switch → erase old) |
| **Not answering** | An account that failed 3 times in about 20 minutes. Nothing is moved until the owner decides |
| **Number matching** | See *device approval* |
| **Owner** | The single user of an Enclave install |
| **Part** | One piece or one full copy of a segment |
| **Passkey** | A WebAuthn credential (Touch ID, Windows Hello, a phone or a security key) bound to the site; phishing-resistant |
| **Passkey to open** | A folder setting that requires a fresh passkey to list, download or share anything inside, even when the vault is open |
| **Piece** | One of the 3 erasure-coded parts of a segment, stored on one account under a random name. The table `piece` also holds full copies |
| **Place in the log** | One of 20. Only an address that has one gets entries of its own. It keeps the place until its last own entry is 24 hours old (D39) |
| **Placement engine** | One function, `plan_places`, that decides every place: for uploads, moves, label changes, removals and repairs. It follows the choice, the labels, health, room, the safety rule and the order |
| **Primary account** | An account that is kept apart, like the main or the office Drive. Used when the owner chooses it, or when the storage pool can't take a normal file |
| **PWA** | Progressive web app; the phone app is Enclave installed to the Home Screen |
| **Recovery codes** | 10 single-use sign-in codes for when the authenticator app or the phone isn't available. They always need the password too |
| **Recovery key / recovery kit** | A printable key that also wraps the vault key; unlocks the vault if the passphrase is forgotten. Different from recovery codes |
| **Repair** | Making the missing parts again after an account closed. The owner starts it (D28) |
| **Round 1, round 2** | The two rounds of building: first the backend of all features, then their screens (D31) |
| **S4** | MEGA's S3-compatible object storage, included with Pro plans; connected with bucket-scoped keys |
| **Safety rule** | Losing any one account never loses a file, except a file whose backup the owner turned off. Every part of a segment goes to a different account, at most one to MEGA (D27) |
| **Segment** | Up to 1 GiB (256 chunks); the unit that is erasure-coded into pieces |
| **Server key (master key)** | The server-side key (in `secrets/` or a KMS) that wraps the data keys of cloud credentials and other server secrets. Never stored in the DB |
| **Service worker** | The browser background script that decrypts streams and downloads (with a lent file key), receives push and caches the app shell |
| **Share key** | A random key per share link, kept only in the URL `#` fragment; wraps the shared file key |
| **Small repair** | One damaged piece is made again by itself, on the same account |
| **Spool** | A capped area on the server's disk (5 GB at most) that holds encrypted segments until their pieces are uploaded and verified. Moves don't use it |
| **Step-up** | A fresh passkey check (within 5 minutes) required for risky actions |
| **Storage pool** | The accounts that fill by themselves with normal files |
| **Test browser** | A small program in `api/tests/` that plays the page in round 1: it signs in, makes keys and encrypts, because the server can't |
| **Timed job** | Work that the worker does at a fixed time or every few minutes. The database remembers its last run, so a missed one runs once (D38) |
| **TOTP** | Time-based one-time password (RFC 6238): the 6-digit code from Microsoft or Google Authenticator; SHA-1, 30 s |
| **Trusted device / trusted approver** | A device that has passed approval (trusted for 30 days); the phone app is the approver that receives approval requests |
| **Tripwire (leaked-password)** | A correct password with 3 wrong codes in a row, or with a denied or expired approval: lock everywhere, sign out all, alert, force a new password |
| **Vault** | The owner's encrypted collection of files and folders |
| **Vault key** | A random 256-bit key created at setup; the root of all file and name encryption; stored only wrapped (by the KEK and by the recovery key) |
| **Vault passphrase** | What the owner types in step 3; never sent to the server |
| **View only** | A share option that serves segments for in-browser viewing but not whole-file download (doesn't stop screenshots) |
| **Worker** | The second program of the server. It does what a request must not wait for, like sending emails. Not the *crypto worker* in the browser |
| **Zero-knowledge** | The server and cloud providers never have the keys or plaintext needed to read files or names |
