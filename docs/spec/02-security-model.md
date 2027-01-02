# 02 · Security model

Enclave is a security product first. This file says what is protected, from whom, how, and what is **not** protected. Anything marked **(proposed)** is a concrete choice made for this spec that the plans left open. Lock each one in with known-answer tests when its feature is built.

## 1. Assets

| Asset | Where it lives | Protection goal |
| --- | --- | --- |
| File contents | Encrypted pieces on Google Drive and MEGA; encrypted segments briefly in the server's upload spool | Confidentiality, integrity, availability |
| File and folder names, stars, Recent history | Encrypted blobs in PostgreSQL | Confidentiality |
| Vault passphrase, vault key, file keys | Passphrase in the owner's head; keys only in browser memory; wrapped copies in PostgreSQL | Never usable outside the browser |
| Cloud credentials (Google refresh tokens, MEGA sessions, S4 keys) | PostgreSQL, envelope-encrypted with the server key | Confidentiality; needed by background jobs while the owner is signed out |
| Owner sign-in secrets (password hash, TOTP secret, passkey public keys, recovery codes) | PostgreSQL | Resist offline cracking; TOTP secret encrypted |
| Audit log | PostgreSQL, hash-chained; weekly signed head hash emailed | Tamper evidence |
| Availability of the vault | Spread across many accounts | No single account loss loses data, except a file whose backup the owner turned off |

## 2. Adversaries and what stops them

| Adversary | Can do | What stops them |
| --- | --- | --- |
| **Cloud provider** (Google, MEGA) or a hacked cloud account | Read, delete or withhold stored pieces | Pieces are ciphertext with random names. 2-of-3 erasure coding or 2 copies, every part on a different account, and at most one of them on MEGA. A weekly integrity check repairs a bad piece, and the owner starts the repair when an account closes |
| **Thief with a full copy of the server disk and database** | Read everything the server stores | Only ciphertext, wrapped keys, hashes and envelope-encrypted credentials. The server master key is in a root-only secret file or KMS, not in the DB. Passwords are Argon2id |
| **Network attacker** | Intercept traffic | HTTPS only (Caddy, HSTS). Share keys sit in the URL `#` fragment, which is never sent over the network |
| **Password thief** | Knows the owner password | Password alone never signs in (it needs TOTP too, or a passkey). A correct password with 3 wrong codes in a row triggers the **leaked-password tripwire** |
| **Phisher** | Fake sign-in page | Passkeys are bound to the real domain and can't be phished. Number matching needs the real screen's number |
| **Attacker with a new device** | Gets past step 1 somehow | New-device approval on the trusted phone. Deny or a wrong number kills the session, bans the IP and locks the vault everywhere |
| **Brute force** | Many tries | Every try is counted before its calculation. Lockouts for each address (5 → 15 min → 1 h → 24 h). A limit for the whole account: after 10 wrong codes with the right password in 24 hours, codes from the app are refused (D39). Rate limits on the other public routes, and a generic error that never says which check failed |
| **Stranger with very many addresses** | Fill the log, the mailbox, the memory or the disk | At most 20 addresses in 24 hours get entries of their own, the others one joint entry an hour. Emails are collected. What is counted is deleted after 90 days at the latest. A request is at most 64 KB long (D39) |
| **Remote attacker from abroad or Tor** | Sign-in attempts | **Not built yet, and a must before anybody else can reach Enclave (D39):** a country allowlist (GeoLite2) and Tor blocking, both checked before credentials. Until then only the owner's own devices can reach it |
| **Share-link recipient or someone who finds a link** | Open the file | Password (with the link key), expiry, download limit, view-only, email confirmation, lock after 5 wrong passwords, alert on every open, revocation |
| **Someone at an unlocked, unattended laptop** | Use the open vault | Auto-lock after idle, step-up for risky actions, "Passkey to open" folders, Lock vault everywhere from the phone |
| **Insider with DB write access** | Hide their tracks | INSERT-only audit table plus a trigger. The hash chain breaks on any edit. The weekly signed head hash is emailed off-server |
| **XSS or malicious dependency in the frontend** | Run script next to decrypted data | Strict CSP, Trusted Types, no third-party scripts, no `dangerouslySetInnerHTML`, keys isolated in a Worker, reviewed and pinned dependencies |

## 3. Trust boundaries

```mermaid
flowchart TB
  subgraph TRUSTED["Trusted: the owner's browser"]
    UI[React UI]
    CW["Crypto Web Worker<br/>(only place keys exist)"]
    SW["Service Worker<br/>(decrypts streams with a lent file key)"]
  end
  ZK{{"Zero-knowledge line<br/>only ciphertext, wrapped keys and ids cross"}}
  subgraph SEMI["Untrusted for confidentiality: the Enclave server"]
    API[FastAPI api]
    WK[Taskiq worker]
    DB[(PostgreSQL)]
    RD[(Redis)]
  end
  subgraph EXT["Untrusted: external services"]
    GD[Google Drive accounts]
    MG[MEGA accounts / S4]
    PUSH[Push services: Apple, Google, Mozilla]
    MAIL[SMTP, Telegram, webhooks]
  end
  UI --> CW
  CW --> SW
  TRUSTED --- ZK --- SEMI
  API --> DB
  API --> RD
  WK --> DB
  WK --> GD
  WK --> MG
  API --> GD
  API --> MG
  WK --> PUSH
  WK --> MAIL
```

The server is trusted for **availability** and to **serve the correct app code**. It is never trusted with plaintext. See "Honest limits" below.

## 4. Key hierarchy (canonical)

```mermaid
flowchart TD
  P["Vault passphrase<br/>(owner's memory)"] -->|"Argon2id 256 MiB, 3 passes"| KEK["Key-encryption key (KEK)"]
  RK["Recovery key<br/>(printed recovery kit)"] -->|unwraps| VK
  KEK -->|"unwraps (AES-256-GCM)"| VK["Vault key<br/>256 random bits, made at setup"]
  VK -->|"HKDF 'enclave/v1/file-wrap'"| FWK["File-wrapping key (AES-KW)"]
  VK -->|"HKDF 'enclave/v1/names'"| NK["Name key (AES-GCM)"]
  VK -->|"HKDF 'enclave/v1/history'"| HK["History key (AES-GCM)"]
  FWK -->|wraps| FK["File key<br/>256 random bits per file"]
  FK -->|"AES-256-GCM per 4 MiB chunk"| C[Encrypted chunks]
  SK["Share key<br/>256 random bits per link,<br/>lives only in URL #"] -->|wraps| FK
  NK --> N["Encrypted file and folder names, stars"]
  HK --> R[Encrypted Recent entries]
```

| Key | Made from | Used for | Where it lives |
| --- | --- | --- | --- |
| Key-encryption key | Passphrase → Argon2id (256 MiB, 3 passes; parallelism 1 in WASM **(proposed)**; salt and params stored per vault) | Unwrapping the vault key | Crypto worker, only during unlock |
| Vault key | 256 random bits at setup | Base key for HKDF; the server stores it only wrapped (by the KEK and by the recovery key) | Crypto worker, imported as a non-extractable HKDF key; raw bytes zeroed right after import |
| File-wrapping key | HKDF-SHA-256 from the vault key, info `enclave/v1/file-wrap` **(proposed)** | Wrapping each file key (AES-KW) | Crypto worker |
| Name key | HKDF, info `enclave/v1/names` **(proposed)** | Encrypting file and folder names and stars | Crypto worker |
| History key | HKDF, info `enclave/v1/history` **(proposed)** | Encrypting Recent entries | Crypto worker |
| File key | 256 random bits per file | Encrypting that file's chunks | Crypto worker; lent to the service worker only while that file plays |
| Share key | 256 random bits per link | Wrapping the shared file's key (and its name) for the recipient | Only in the link's `#key=` fragment |
| Recovery key | Random, shown once in the recovery kit | A second wrap of the vault key | On paper; never stored |
| Server key (master) | Random, in `secrets/` or a KMS | Envelope-encrypting cloud credentials, the TOTP secret and alert channel secrets | Server only; never in the DB, code, git or env vars |
| Audit signing key | Ed25519 key pair | Signing the newest audit hash weekly | Private key in `secrets/` |

**Vault key handling detail (proposed).** WebCrypto can't wrap or export an HKDF key, so the vault key is stored as AES-256-GCM ciphertext. It is encrypted twice: once under the KEK and once under the recovery key. On unlock, the worker decrypts the 32 bytes, imports them as a non-extractable HKDF base key, derives the three working keys, and overwrites the byte buffer.

**Rotating the vault key** generates a new vault key and re-derives the working keys. It re-wraps every file key, re-encrypts names and history, and re-wraps the new vault key under the KEK and recovery key. File contents are never re-uploaded.

## 5. Encryption formats

**Chunk format (proposed canonical).** Each stored chunk is exactly **4 MiB = 4,194,304 bytes**, except the last chunk of a file:

```
chunk = nonce (12 bytes, random) || ciphertext || GCM tag (16 bytes)
plaintext bytes per full chunk = 4,194,304 − 28 = 4,194,276
AAD = file_id (16-byte UUID) || chunk_index (uint64 big-endian) || is_last (1 byte: 0x00 or 0x01)
```

- The AAD binds each chunk to its file and position, and the `is_last` flag stops truncation (dropping the final chunks). The original backend plan bound only the file ID and chunk number. The frontend plan added `is_last`, and this spec adopts it.
- Fixed sizes mean a plaintext byte offset maps directly to a chunk index. That makes streaming and seeking simple.
- **Segment** = up to 256 chunks (1 GiB), the unit split into erasure-coded pieces.

**Names (proposed).** `base64url(nonce(12) || AES-GCM(name_key, utf8(name) padded to a multiple of 32 bytes) || tag(16))`. Padding hides exact name lengths.

**File sizes.** The server knows each file's ciphertext size, so it knows roughly how big files are. The exact plaintext size is stored only inside the encrypted manifest. The data model column `padded_size` holds the ciphertext size.

**Manifest.** Per file: the wrapped file key, the encrypted name, the chunk count, segment and piece locations, and each chunk's SHA-256 (of the ciphertext, which the server verifies on upload). It is served by `GET /files/{id}/manifest`.

**Randomness.** Only `crypto.getRandomValues` and WebCrypto key generation in the browser, and `secrets` / `os.urandom` on the server. Never `Math.random`.

## 6. Strict sign-in (server-enforced except step 5)

```mermaid
flowchart TD
  A[Request that wants a calculation] --> G{"Count the try.<br/>Is this address locked?"}
  G -- locked --> B["423, and the time that is left<br/>every request: login_attempt<br/>one audit event + alert<br/>per address in 24 hours"]
  G -- ok --> M{Method}
  M -- passkey or security key --> PK["WebAuthn assertion<br/>challenge, signature, UV, sign counter"]
  M -- fallback --> PW["Email, password AND code in one request<br/>(the code of the app, or a recovery code)"]
  PK --> D{"Known device cookie?<br/>trusted under 30 days"}
  PW -->|"anything wrong"| NO["The same general no.<br/>The try stays in the database"]
  PW -->|"correct password, 3rd wrong code in a row"| TW["Leaked-password tripwire:<br/>lock vault everywhere, sign out all,<br/>high-priority alert, force new password"]
  PW -->|both correct| D
  D -- yes --> S[Session issued]
  D -- no --> NA["Device approval: 2-digit number shown,<br/>push to trusted phone, 2-minute expiry"]
  NA -- phone taps matching number + passkey --> S
  NA -- "deny / wrong number" --> K["Kill session, ban IP,<br/>sign out everywhere, lock vault"]
  NA -- expired --> TW
  NA -- "no phone: recovery code" --> S
  S --> U["Browser: vault passphrase → Argon2id → unwrap vault key<br/>(passphrase never sent)"]
```

**Before any calculation: count the try (D39).** This holds for every route that lets the server calculate before anybody is signed in: `POST /auth/password`, `POST /auth/recovery-code` and `POST /setup`.

- **5 tries for each address, then a lock** of 15 minutes, then 1 hour, then 24 hours. The count is 0 again after a complete sign-in from this address, or after 24 hours without a wrong try. It stands in PostgreSQL, so it also works without Redis.
- **Counted before the calculation.** Otherwise 50 tries at the same moment would all get through, because none of them is counted yet. A complete sign-in takes its try back. A start of the setup counts like a wrong try, until the setup is finished.
- **A locked address gets `423` with the time that is left,** without any calculation. Trying again does not make the lock longer. A lock is only for signing in: who is signed in goes on working, and can sign out.
- **The page hears two numbers:** how many tries are left, and how long the lock lasts. They depend only on the address, never on what was wrong, also when the tripwire fires. Otherwise they would tell that the password was right.
- **Whose address?** Only Caddy (and Vite while building) may tell the server the address of a visitor, and to Caddy only what stands directly in front of it. The server reads `X-Forwarded-For` from the right side and stops at the first address that is not ours, so nobody can make one up. From IPv6 the whole network (`/64`) counts as one address, because one visitor owns all of it. Only in the network of Tailscale (`fd7a:115c:a1e0::/48`) each address counts by itself.
- **Later:** a ban (feature 7), and the country and Tor before anybody else can reach Enclave. These answer `403` with a generic message that never says which rule it was.

**What strangers leave behind (D37, D39).** Entries in the log stay forever, so a stranger must not be able to make it longer without end.

- Each new lock makes one audit event with its alert. While an address is blocked, for whatever reason, its requests make at most **one more in 24 hours**.
- At most **20 addresses in 24 hours** get events of their own. From the next one on there is **one joint event**: at once, and then at most one an hour, with the number of addresses and of tries.
- A try with the right password always has its own event, until the limit for the whole account is reached.
- Every request is counted in `login_attempt`, where old rows are deleted.

**Step 1: prove it's you.**

- **Passkey or security key (default).** `POST /auth/passkey/options` issues a one-time challenge, and `POST /auth/passkey/verify` checks the signature, user verification and sign counter. Settings: RP ID is the domain, `userVerification: required`, discoverable credentials, attestation `none` **(proposed)**.
- **Fallback:** the email, the password **and** a TOTP code, checked together. One without the other is always rejected, and a code can't be reused. A recovery code works in place of the TOTP code (`POST /auth/recovery-code`), also for a normal sign-in.
- A setting, "Passkey or security key required", keeps password + code as a fallback only. "Always ask for a code" adds TOTP even after a passkey (off by default).

**Step 2: approve a new device.**

- A browser without a valid device cookie gets a pending approval with a random 2-digit number (10–99).
- The server pushes it to trusted devices over Web Push and WebSocket. The phone shows 3 numbers, one of them correct, and the owner must tap the match within 2 minutes, then confirm with the phone's passkey.
- **Deny or a wrong number:** that session is killed, the IP banned, every session signed out and the vault locked everywhere.
- **Expired:** treated as suspicious and triggers the tripwire.
- **No phone nearby:** a single-use recovery code, together with the password (see §7).
- Known devices skip this step for 30 days. The device token is random and stored as a hash.

**Step 3: session.**

- A random 256-bit token in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie, stored server-side only as a SHA-256 hash.
- 12-hour absolute lifetime (setting: 4, 12 or 24 h) and a 30-minute idle timeout.
- A new token is issued after sign-in and after step-up.
- A CSRF header (`X-CSRF-Token`) is required on every write. Its value is calculated from the session token for this one purpose: HMAC-SHA-256 with a fixed name. So it is never the same as the hash in the database. The page reads it from a second cookie without `HttpOnly`. There are no bearer tokens in `localStorage`.

**Step 4 (browser only): unlock the vault.** Only after steps 1–2 does `GET /vault` return the wrapped vault key and the Argon2id salt and parameters. The browser derives the KEK from the passphrase and unwraps the vault key. The passphrase never reaches the server. The vault auto-locks after 15 min idle (setting: 5, 15 or 60 min).

**Leaked-password tripwire (D36).** A correct password with **3 wrong codes in a row**, or a denied or expired device approval, means the password is probably known to someone else. Enclave locks the vault everywhere, signs out every device, sends a high-priority alert and forces a new password at next sign-in.

- **One mistyped code is not an alarm.** Only a complete sign-in sets the count back to 0, time does not. A wrong recovery code and a used code count like a wrong code. Every one leaves its trace in the database.
- **The answer is always the same general "no",** also for the third one. So nobody learns that the password was right.
- **The way back in:** the old password with a right code, or with a recovery code, opens only one thing: set a new password, which must be different. Everything else stays closed until that is done. Then the owner is signed in, and the count is 0.
- More wrong codes after the alarm don't end the session in which the owner chooses the new password.

**The limit for the whole account (D39).** A thief with the password and many addresses gets around the limit for one address. So with the right password, only **10 wrong codes in 24 hours** are possible, from all addresses together.

- After that, **codes from the app are not even looked at,** until the first of the ten is 24 hours old. Also a right one is refused. So a thief has a chance of about 1 in 33,000 a day.
- **The owner always has a way in:** a recovery code still works, and later a passkey, because nobody can guess those. A new password sets the count back to 0.
- The answer stays the same general "no", after the same work. Only the alert says it: it has no switch and never waits.
- A wrong recovery code and a used code count too. A refused code counts for the address and for the tripwire, but it does not make this time longer.

**Step-up for risky actions.** These need a passkey check within the last 5 minutes (`require_recent_passkey` dependency, `POST /auth/step-up`):

- Sharing
- Exporting keys or downloading the recovery kit
- Deleting forever and emptying the bin
- Adding or removing storage, and changing an account's label, name, limit or order
- Changing storage rules: a folder's rule, the choice of a saved file, or how normal files are kept
- Moving a file or folder to another folder, when that moves its parts to other accounts
- Starting a repair
- Changing security, alert or bin settings
- Changing the authenticator or passkeys

Adding a file with a choice, asking "where would this go?", and pausing or resuming a move need no passkey, because none of them makes a saved file less safe.

## 7. Authenticator app (TOTP) and recovery codes

- **Standard TOTP** (RFC 6238) with SHA-1, 6 digits and a 30-second period, because every app supports these settings. It works with Microsoft Authenticator, Google Authenticator, 1Password, Aegis and others.
- **Setup** (Security → Authenticator app, after step-up; in the first-time setup without step-up, because there is no passkey yet):
  - The server creates a random 160-bit secret and shows it once, as a QR code (`otpauth://totp/Enclave:<email>?secret=…&issuer=Enclave`) and as a text key.
  - It only turns on after the owner types a correct code back.
  - **The first-time setup is finished with this first code (D36).** Until then, `POST /setup` may start again: it replaces the unfinished owner and ends its session. After that it is closed for good. An unfinished owner can reach only the setup of the authenticator.
- **Storage.** The secret is AES-GCM encrypted under the server key. It is never logged and never shown again. Moving to a new phone means setting it up again.
- **Checking.** The current window is accepted, plus ±1 window for clock drift. A code from an already-used window is refused. Comparison is constant-time, and wrong codes count toward the tripwire, the lockouts and the limit for the whole account. When two requests bring the same code at the same moment, the database decides that only one is accepted.
- **Recovery codes (canonical: one set of 10).**
  - The Security screen shows "Recovery codes · 8 of 10 left · each works once". This spec treats the backend plan's "backup codes" and the sign-in screen's "recovery code" as **one set of 10 single-use codes**. They work when the authenticator app is unavailable and when the phone isn't nearby for device approval.
  - A recovery code always needs the password too, works once, and a wrong one counts like a wrong code.
  - The codes are stored as Argon2id hashes, all of one set with the same salt. So one calculation is enough to look one up, and a wrong code takes as long as a wrong password. Regenerating needs step-up and cancels the old set. Every use is audited and alerted.
- **Every change is loud.** Adding, replacing or removing the authenticator needs step-up, writes an audit event and sends an alert. Removal is refused if no passkey would be left.
- **Not used:** Microsoft Authenticator's tap-to-approve push only works for Microsoft accounts. Enclave uses its own number matching on its own phone app, and authenticator apps only supply 6-digit codes.
- **Don't confuse:** *recovery codes* (sign-in fallback, 10 single-use codes) are different from the *recovery key / recovery kit* (unlocks the vault if the passphrase is forgotten).

## 8. Folder, share and delete protections

- **"Passkey to open" folders.** This is checked on every list, download and share call for that folder and everything inside it. The browser gets a step-up prompt.
- **Share links.**
  - Format: `/s/{token}#key=…`. The server stores only a token hash, the file key wrapped with the share key, and the name encrypted with the share key. The `#` part never reaches any server.
  - **With a password (proposed):** the unwrapping key = HKDF(share key ‖ Argon2id(password, link salt)), so the recipient needs both the link and the password. The server also keeps a separate Argon2id verifier of the password only to count wrong tries. 5 wrong tries locks the link until the owner unlocks it.
  - Expiry, download limits, view-only and revocation are enforced when segments are served. "Recipient confirms email" sends a one-time code before anything is served.
  - "View only" serves segments for in-browser viewing but never the whole-file download. That **stops casual saving, not screen capture**, and the UI says so.
  - Every open, download and wrong password goes to the access log and is alerted.
- **Recycle bin and crypto-shredding.**
  - Deleting sets `deleted_at`. After the retention period, the purge job **destroys the wrapped file key first**, then deletes the pieces, then empties the provider's trash. Any leftover copy can never be decrypted.
  - Delete forever and Empty bin need step-up.
- **Mass-delete guard.** A Redis counter trips at 50 deletes in 10 minutes. Further deletes are blocked until a passkey confirm, and the owner gets an alert.

## 9. Alerts

- **Event → entry and alert → worker.** The entry in the log and its alert are saved in the same DB transaction as the action. So an alert can never fire for something that didn't happen, nothing happens without a log entry, and no alert gets lost when Redis, the worker or the mail server is off (D38).
- **Channels:** email (SMTP), Web Push to the installed app, a Telegram bot and webhooks (Discord, Slack). Each is verified with a test message before use. For email this is the first message, right after the setup. Before the setup is finished, nothing is sent.
- **Always on, without a switch:** the tripwire, a used recovery code, a new owner password, a new authenticator, the limit for the whole account (D39), a job that failed twice in a row, and the test alert. Signing out sends nothing.
- **Rules, each with a switch** (all on at the start, only the daily digest is off):
  - Any sign-in
  - A failure or lockout
  - A new device or network, and a new country once the country check exists (high priority)
  - A share link opened
  - An API key used from a new IP
  - The recovery kit downloaded or the vault key changed
  - A storage account stops answering (high priority), with a reminder every day until it is solved
  - An optional daily digest at 08:00
- **Wrong sign-ins are collected.** The first one sends an email at once, then there is at most one email every 15 minutes, with the number of tries. Tries where the password was right count apart from those where it was wrong, each with its own 15 minutes. So the first try with the right password never waits. An email that is on its way counts too. The tripwire never waits.
- **Locks are collected too (D39),** with 15 minutes of their own. So they never hold back an email about the right password. Very many addresses make one email for each joint entry, at most one an hour.
- **What an email says:** what happened, when (in the owner's time zone), and what to do if it was not the owner. The advice fits the moment when the email is sent: after the tripwire, or after a new password, it is a different one. It says when the password was right, and when codes from the app are refused also until when, and that a recovery code works. It says from which address it came, with brackets (`203[.]0[.]113[.]7`), so that no mail program makes a link out of it (D39). It never holds a password, a code, an email address, a file name or **a link**: so an email with a link is a fake.
- **Delivery.** Every alert is tried again, with longer and longer waits, until it is delivered. At worst it comes twice. Delivery status is stored, which drives the "Alert delivery" card.
- **High priority** (new device, tripwire, account not answering) means: on the phone, the alert also comes through "Do Not Disturb" (feature 8).
- **Push payloads carry no file names:** only an event type and an id. The app fetches details after opening.

## 10. Tamper-evident audit log

- Each row stores `hash = SHA-256(previous_hash || canonical_json(event))`. Canonical JSON means UTF-8, sorted keys and no insignificant whitespace. The genesis `previous_hash` is 32 zero bytes.
- **Each row has a format number,** and it belongs to the hash. Format 1 covers `format`, `seq`, `at` (UTC, always six digits after the second), `kind`, `actor`, `result`, `device`, `ip`, `country` and `details`. So old rows can still be checked when a later format calculates in another way. The hash is calculated from what the database gives back, because jsonb and times can come back written differently.
- **The numbers have no gaps.** The newest number and hash also stand in a row of their own, `audit_head`. Writing an entry locks this row and takes the next number, in the transaction of the action. So a request that is undone leaves no gap.
- **Entries stay forever** (D37). The app's DB role has `SELECT` and `INSERT` on `audit_event`, but no `UPDATE`, `DELETE` or `TRUNCATE`. A trigger refuses all three for every role, as a second guard. Migrations use a separate role.
- `POST /audit/verify` walks the chain and reports the first number from which it does not fit: a changed entry, a missing one in the middle, or missing ones at the end (`audit_head` knows the newest number).
- **What never gets in:** file and folder names, email addresses, passwords, codes, tokens. `details` takes only fixed words, whole numbers, yes or no, and ids. Plain text is refused, also while the server runs.
- **The known limit:** who controls the whole database can switch the guard off and rewrite the whole chain, with a new `audit_head`. The check then finds nothing. Only the signed weekly copy, which is outside of the database, shows it.
- **Weekly:** the newest hash is signed with Ed25519 and emailed to the owner, so even full server access can't quietly rewrite older history.
- `GET /audit/export` downloads the log plus signatures ("Export signed log").

## 11. Hardening summary

Full checklists are in `04-backend.md`, `05-frontend.md` and `08-dev-environment.md`.

- **Server:**
  - Argon2id password hashes. Every try to sign in is counted before its calculation (D39), and the other public routes have rate limits.
  - Envelope-encrypted credentials, and logs scrubbed of secrets.
  - Strict headers from Caddy (CSP, HSTS, `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`).
  - CORS only for the app's own origin, capped request bodies (64 KB, and a larger limit only for the chunks of an upload), and locked dependencies (`uv.lock` with hashes, `pip-audit`).
  - `ruff`, `mypy --strict` and `bandit` in CI. The DB role can't change tables.
  - Non-root, read-only containers with all capabilities dropped. The clock is kept in sync.
- **Browser:**
  - A strict CSP with `'wasm-unsafe-eval'` only for Argon2id WASM, and Trusted Types enforced.
  - No third-party scripts or CDNs, and COOP/CORP `same-origin`. `Permissions-Policy` allows passkeys only for the origin.
  - Share keys are removed from the address bar after reading. Previews never execute code (SVG only via `<img>`, HTML as plain text).
  - Exact dependency versions.

## 12. Honest limits (what Enclave does NOT protect)

An AI or developer building this must not claim more than this.

1. **Metadata is visible to the server:** how many files exist, their approximate sizes, when they were uploaded and accessed, the folder tree's shape (parent links, not names), which accounts hold which pieces, the label of each account, the place chosen for a folder or file, and IP addresses.
2. **A compromised server can serve malicious JavaScript.** This is the fundamental limit of web-based end-to-end encryption. Someone who controls the server (or the deploy pipeline) can change the app code so the next unlock leaks keys. Mitigations: self-hosting, strict CSP, deploy hygiene, monitoring, and keeping the server minimal. A future option is signed builds that the owner can verify.
3. **A compromised device or browser** (malware, malicious extension) can read whatever is decrypted on it.
4. **View-only shares can't stop screenshots or screen recording.**
5. **Forgetting both the passphrase and the recovery kit means the files are gone for good.** There is no backdoor, by design.
6. **Cloud providers can still delete data or close accounts.** Redundancy covers one account at a time. Losing several accounts holding pieces of the same segment can lose that segment.
   - **If Google closed all accounts together,** files kept as 3 pieces would be lost, because at least 2 of the 3 pieces are on Google. A full copy on Google with a backup on MEGA survives that.
   - **Until a closed account is repaired,** one more closed account can lose files. That is why Enclave reminds the owner every day.
   - **A file whose backup was turned off** is lost when its one account closes. The screen says so before the owner chooses it.
7. **Provider terms of service.** Pooling many free accounts may conflict with a provider's terms, so check Google's and MEGA's current terms (see `11-open-questions.md`).
8. **The push services** (Apple, Google, Mozilla) see that a notification was sent and when, but not its contents.
9. **Somebody with very many addresses can be a nuisance (D39).** They can keep the sign-in busy for a while, and with the right password also keep the codes from the app refused. Nobody gets in with that, and a recovery code still works.
