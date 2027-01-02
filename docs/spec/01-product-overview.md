# 01 · Product overview

## The problem

The owner has important files: identity documents, finance records, family videos and server backups. They want them in the cloud, but:

- A single cloud provider can read the files, can lose or lock the account, and a free tier is small.
- Free storage is plentiful when spread over several accounts (Google gives 15 GB per account, MEGA gives 20 GB per account), but juggling many accounts by hand is painful and unsafe.
- Existing self-hosted pooling tools (like 9Drive) put many accounts behind one UI. They still trust the server with plaintext, and their sign-in is not strict enough for highly sensitive files.

## The product

**Enclave** is a personal web app, self-hosted on a small VPS or home server. It works like one big private drive:

- It **joins many Google Drive and MEGA accounts** into one **main pool**, added and managed entirely from the web UI. Free accounts are enough. Nothing is configured on the server.
- It **keeps some accounts apart**. Each account is either in the **storage pool**, which fills by itself, or a **primary account**, for an account the owner uses every day, like the main or the office Drive.
- It **encrypts everything in the browser** (zero-knowledge). Google, MEGA and even the Enclave server see only random-named encrypted pieces.
- It **spreads every file across accounts** as 3 pieces where any 2 rebuild it (or 2 full copies on different accounts), so one lost, locked or hacked account loses nothing. The only exception is a file whose backup the owner turned off.
- It **guards the front door hard**: passkey or password + authenticator code, phone approval for any new device, a vault passphrase, lockouts, instant alerts and a tamper-evident log. Before anybody else can reach it, a country allowlist and Tor blocking too (D39).

## Who uses it

| Person | What they do | Access |
| --- | --- | --- |
| **Owner** (only user account) | Everything: files, folders, storage accounts, sharing, security settings | Full, after the 3-step sign-in |
| **Share recipient** (anyone the owner sends a link to) | Opens one shared file in their browser, with password, expiry and download limits | Only that file, only through the link; no account |
| **Trusted phone** (the owner's own phone) | Approves new devices, receives push alerts | Installed web app, signed in with the owner's passkey |
| **Scripts** (optional, e.g. a home server backup job) | Upload into one folder with a scoped API key | Designed in the UI; see `11-open-questions.md` |

Enclave is **single-owner by design**. There are no teams, roles or multi-user sharing of the vault.

## Goals

1. **Nobody but the owner can read the files.** That includes the cloud providers, a thief with a full copy of the server and database, and someone who steals the password.
2. **No single account failure loses data.** Accounts can be removed, closed or rate-limited without loss. The only exception is a file whose backup the owner turned off, after the screen said what that means.
3. **Use free storage safely.** Every piece or copy of a file goes to a different account, and at most one of them to MEGA.
4. **The owner decides where a file lives.** The normal way needs no extra click. A file can also be kept off one side of the main pool, or put on one exact primary account.
5. **Any file size.** A 40 GB video uses the same path as a 40 KB note. Uploads resume, and videos stream and seek without a full download.
6. **Know about every access.** Every sign-in, failure, share open and key change is alerted within seconds and logged permanently.
7. **Simple to run.** One Docker Compose stack, with every account and setting managed from the UI.
8. **A learning project.** It is built feature by feature so the owner understands each piece of logic (see `07-build-plan.md`).

## Feature catalogue

### Sign-in and account security

- **Strict 3-step sign-in** on one screen with steps:
  1. **Verify it's you:** a passkey (Touch ID, Windows Hello, a phone) or a hardware security key (YubiKey). The fallback is the owner password **plus** a 6-digit authenticator code, always together.
  2. **Approve this new device:** a browser that has never signed in shows a 2-digit number. The owner's phone shows 3 numbers, and the owner taps the matching one within 2 minutes. Known devices skip this step for 30 days. If the phone isn't nearby, a single-use recovery code works instead.
  3. **Unlock your vault:** the vault passphrase is typed in the browser. The key is derived locally with Argon2id and never sent to the server.
- **Authenticator app (TOTP).** Works with Microsoft Authenticator, Google Authenticator, 1Password, Aegis and similar apps. Setup is by QR code. There are 10 single-use recovery codes, which work in place of a code together with the password, and an optional "always ask for a code", even after a passkey.
- **Lockouts:** 5 failed tries per IP → 15 min lockout, then 1 h, then 24 h. And a limit for the whole account: after 10 wrong codes with the right password in 24 hours, codes from the app are refused for a while. A recovery code still works (D39).
- **Risk checks:** a country allowlist (default: Sri Lanka only) and Tor blocking. They are built before anybody else than the owner can reach Enclave, not earlier (D39).
- **Leaked-password tripwire:** a correct password with 3 wrong codes in a row, or with a denied approval, locks the vault everywhere, signs out all devices and forces a new password (D36).
- **Step-up:** risky actions ask for a fresh passkey tap.
- **Sessions:** 12-hour sessions (setting: 4, 12 or 24 h). The vault auto-locks after 15 min idle (setting: 5, 15 or 60 min). There are "Sign out other devices" and "Lock vault everywhere" buttons.
- **Security center** with a protection score (for example "92 of 100") and a list of anything left to fix.

### Vault and encryption

- Zero-knowledge end-to-end encryption with AES-256-GCM, in 4 MiB chunks.
- A unique random key for every file. File names, folder names, stars and Recent history are encrypted too.
- **Recovery kit** (a printable recovery key) and a "Verify recovery kit" check.
- **Rotate vault key**: this re-wraps every file key in the browser, and nothing is re-uploaded.
- Crypto-shredding on permanent delete: the key is destroyed first, so leftover pieces in a provider's trash are unreadable.

### Main pool and cloud accounts

- **The main pool** is all connected accounts together. Every account has one label, asked when it is added and changed on the Main pool page:
  - **Storage pool:** filled by itself with normal files.
  - **Primary account:** kept apart, for an account the owner uses every day.
- **Any number of Google Drive accounts, and MEGA**, added from the UI. MEGA allows one free account per person. The mockups show 5 free accounts: G1–G4 and M1.
- **Google Drive:** the owner signs in with Google in a popup, using the `drive.file` scope, so Enclave can only see files it creates. There is a one-time setup of the owner's own Google OAuth client ID and secret.
- **MEGA:** email + password + 2FA code entered once. Enclave keeps only the session, never the password. Pro accounts can connect with **S4** (S3-compatible) keys instead. S4 stays in the plan but is not used now.
- Free or paid is detected automatically from the quota. Each account has a "use at most" cap, an "Accept new files" switch and a priority order inside its own group (drag to reorder), plus health status ("Healthy", "Reconnect in 3 d", "Downloads paused", "Not answering").
- **Three ways to add a file:**
  1. **Normal:** 3 pieces in the storage pool. A primary account is used only when the pool can't take all 3.
  2. **Leave one side out:** off the primary accounts (3 pieces, storage pool only), or off the storage pool (a full copy on each of 2 primary accounts).
  3. **Choose a primary account:** a full copy there and, with the backup on, a second one in the storage pool.
- **The choice stays with the file** until the owner changes it. A folder can have its own rule. Its files and the folders inside follow that rule, unless they have their own.
- **The window shows the place first:** which accounts get the file, how much space it takes and how safe it is.
- **How normal files are kept** is one setting for the whole vault: "3 pieces" (any 2 rebuild, the default) or "2 full copies" (one on Google, one on MEGA).
- **Removing an account or changing its label** first moves what it holds to other accounts. Nothing is lost.
- **When an account closes,** the owner gets an alert and the files still open from the other accounts. Nothing is moved until the owner starts the repair.
- **Weekly integrity check** re-hashes every piece and repairs a bad piece from the other two.
- **Download-limit fallback:** Enclave reads from Google first and from MEGA only when it is needed. When MEGA pauses downloads, files still open from the other pieces.

### Files and folders

- Nested folders to any depth, created inside any folder, with drag to move.
- Per-folder settings: where its files live, **"Ask for passkey to open"** (an extra lock, even when the vault is open) and **"Hide from Recent"**.
- File list with a protection badge, "stored on" chips (G3, G4, M1; a star means a primary account), size and modified time. A details panel shows the cipher, key status, random cloud name, last integrity check, where each piece lives (with a button to change it) and sharing status.
- **Search runs on the device**, over decrypted names, never on the server.
- Previews decrypt only in the browser.

### Uploads, downloads and large files

- Uploads are encrypted on the device in 4 MiB chunks, are resumable after a refresh, crash or dropped connection, and have no file-size cap.
- A live transfers panel shows encrypting %, uploading pieces % and "Saved on 3 accounts". An upload that has no room waits under "Needs your choice".
- **Streaming playback:** videos start fast and can seek. Decryption happens in a service worker.
- Downloads stream to disk at any size.

### Sharing (locked-down links)

- The link format is `https://<domain>/s/<id>#key=…`. The key is in the `#` fragment, which browsers never send to any server.
- Options:
  - Password (sent through a different app)
  - Expiry (1 hour, 1 day, 7 days, custom)
  - Download limit
  - View only (no download)
  - Recipient confirms their email with a one-time code
  - Alert on every open
  - Watermark the preview
- Links lock after 5 wrong passwords. Every open, download and wrong password goes to a per-link **access log** and triggers an alert.
- The **Shared links** page lists all links (active, used up, expired, revoked), with renew and revoke, plus **defaults for new links** ("Strict links": every link must have a password and an end date).

### Recent, Starred, Recycle bin

- **Recent:** an encrypted activity history (opened, uploaded, edited, shared), with a "Keep history" switch and Clear history.
- **Starred:** stars are saved inside the encrypted vault and follow the owner across devices. There is an optional "keep starred files on this device" setting (still encrypted, wiped on sign-out).
- **Recycle bin:** deleted items stay encrypted for 30 days (setting: 7, 30 or 90), then the key is destroyed and the pieces are erased, provider trash included.
  - Restore and Restore all.
  - Delete forever and Empty bin need a passkey.
  - **Mass-delete guard:** 50+ deletes in 10 minutes pauses deleting and alerts.

### Alerts and audit

- **Channels:** email, phone push (installed web app), Telegram bot and webhooks (Discord, Slack). Each channel has a "Send test alert" button.
- **Always on:** the leaked-password tripwire, a used recovery code, a new owner password, a new authenticator, a background job that failed twice (D38), and the limit for the whole account (D39).
- **Alert rules, each with a switch:**
  - Any sign-in, even the owner's
  - A failed sign-in or a lockout
  - A new device or network, and a new country once the country check exists (high priority)
  - A share link opened
  - An API key used from a new IP
  - The recovery kit downloaded or the vault key changed
  - A storage account stops answering (high priority)
  - An optional daily digest at 08:00
- **Activity & alerts page:**
  - Tamper-evident log status ("chain verified") with Verify again
  - A blocked-attempts chart (7 days) and the top blocked sources
  - Alert delivery stats (sent, delivered, median delay)
  - A filterable audit log with the entry hash shown on every row
  - Export signed log
- A weekly signed copy of the newest log hash is emailed to the owner.

### Phone app

- The same web app, installed to the phone's Home Screen (a PWA). It approves new sign-ins with number matching, receives push alerts, can lock everything or sign out everything, and can browse and play files.

### API keys (designed in UI)

- Scoped keys for scripts, for example "backup-script: Upload only, /Backups, from 10.0.0.12 only, expires Feb 28, 2027". A key is shown once, stored as a hash, and every use is alerted. An upload with a key follows the folder's rule; a script can't choose where a file goes. See `11-open-questions.md` for the build slot.

## Non-goals (v1)

- Multiple users, teams, roles or shared vaults.
- Server-side search, previews, thumbnails or virus scanning (the server can't see contents).
- Collaborative editing or office-document editing.
- A native mobile or desktop app or a background sync client (the PWA is enough for v1).
- Providers other than Google Drive and MEGA (the adapter design allows adding them later).
- Server-side rendering (there is nothing the server can render; see `10-decisions.md`).
- Recovering files when both the passphrase and the recovery kit are lost. This is impossible by design.

## Inspiration: 9Drive, and what Enclave changes

9Drive (GitHub `zenhosta/9drive`, Apache-2.0) is an open-source tool that pools cloud storage accounts behind one web UI. Researched in November 2026:

| 9Drive | Enclave |
| --- | --- |
| Express/TypeScript backend, MySQL with Prisma | FastAPI (Python, async), PostgreSQL with SQLAlchemy 2 async |
| React + Vite frontend, glassmorphism (blur 25px) | React + Vite frontend, same glass look, with strict CSP and Trusted Types |
| Server sees plaintext files | **Zero-knowledge:** browser-side encryption, and the server sees ciphertext only |
| Single `TOKEN_ENCRYPTION_KEY` from an environment variable for cloud tokens | Envelope encryption: a per-credential data key wrapped by a master key in a secret file or KMS |
| `MAX_UPLOAD_BYTES` 5 GB cap | No file-size cap: chunked, segmented and resumable |
| Upload routing policies (which account gets a file) | Placement engine: a storage pool and primary accounts, 2-of-3 erasure coding or full copies, and a choice for each folder or file |
| Bearer tokens | `HttpOnly` `Secure` `SameSite=Strict` session cookies + CSRF |
| Standard login | Passkeys, TOTP, number-match device approval, lockouts, tripwire, alerts, hash-chained audit log, and geo and Tor blocking before anybody else can reach it |

## Provider facts that shape the design (as researched Nov 2026; re-check before relying on them)

- **Google Drive:** 15 GB free per account, shared with Gmail and Photos, which is why the UI asks for a "use at most" cap and advises a small one for an account that is used every day. With the `drive.file` scope the app can only see files it created. Google has a daily per-account upload limit, which the scheduler spreads across accounts. OAuth apps left in "Testing" status get authorizations that expire after 7 days; see `11-open-questions.md`.
- **MEGA:** 20 GB free per account. Free accounts have a dynamic **transfer (download) quota**, and MEGA has an inactivity policy for free accounts. MEGA has no official Python SDK, so the backend uses the community library `async-mega-py`, pinned and behind an adapter. **MEGA S4** is S3-compatible object storage included with Pro plans, and it shares the account's quota.

## What success looks like

The four gates in `07-build-plan.md`:

1. Every sign-in, lockout and audit-chain test passes.
2. A file still opens with any one storage account switched off, except a file whose backup was turned off.
3. A shared link opens in a fresh browser, and a restore from the bin works.
4. A full test restore onto a fresh server passes. Only then do real files go in.
