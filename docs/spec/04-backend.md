# 04 · Backend (FastAPI)

The backend is an **API-only, async, I/O-heavy** Python service. Most of its time goes to streaming encrypted pieces to and from Google Drive and MEGA, holding long-lived connections (WebSocket, alerts) and validating every input strictly. Why FastAPI and not Django: see `10-decisions.md` (D1).

Items marked **(proposed)** were added in this spec so that every UI control has a backend route or column. They were not in the original plan and are open to change.

## 1. Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| API framework | **FastAPI** on **Uvicorn** (ASGI) | Async, typed, streaming and WebSockets built in, OpenAPI generated |
| Validation and config | **Pydantic v2**, **pydantic-settings** | Strict request models; settings read from files, not code |
| Database | **PostgreSQL 16+** via **SQLAlchemy 2.0 async** + **asyncpg**; **Alembic** migrations | Real async transactions, row locks, JSONB (replaces 9Drive's MySQL) |
| Cache, rate limits, pub/sub | **Redis** (or Valkey) | Approval channels, job queue, WebSocket fan-out. Not the lockouts: these counts stand in PostgreSQL (D39) |
| Background jobs | **Taskiq** with a Redis broker (arq also works) | Async-native workers |
| Passkeys | **`webauthn`** (py_webauthn by Duo Labs) | WebAuthn ceremony, CBOR, signature checks |
| Authenticator codes | **`pyotp`** | TOTP (SHA-1, 6 digits, 30 s) |
| Password hashing | **`argon2-cffi`** (Argon2id) | Memory-hard |
| Server-side crypto | **`cryptography`** (AES-256-GCM, Ed25519) | Envelope-encrypts cloud credentials and secrets; signs audit exports |
| Erasure coding | **`zfec`** | Makes 3 pieces from each encrypted segment, chunk by chunk; any 2 rebuild it |
| Google Drive | Drive API v3 over **`httpx`** + **`google-auth`** | Async resumable uploads, `drive.file` scope |
| MEGA account | **`async-mega-py`**, pinned, behind an adapter | Community library (no official Python SDK) |
| MEGA S4 | **`aioboto3`** (S3 API) | Bucket-scoped keys for Pro accounts |
| Alerts | **`aiosmtplib`**, **`pywebpush`**, **`httpx`** | Email, Web Push, Telegram, webhooks |
| Location checks | MaxMind **GeoLite2** (`geoip2`) + Tor exit list | Country allowlist, Tor blocking (GeoLite2 needs a free MaxMind license key). **Not built yet:** before anybody else can reach Enclave (D39) |
| Observability | **`structlog`**, OpenTelemetry, Prometheus | JSON logs that never contain secrets or file names |
| Tests | **pytest**, **pytest-asyncio**, httpx `AsyncClient` | Run inside the api container against the Compose Postgres and Redis (separate `enclave_test` DB) |
| Tooling | **uv** (deps + lock), **ruff**, **mypy --strict**, **bandit**, **pip-audit** | Locked, typed, linted, scanned |
| Containers | Docker Engine + Docker Compose | Same services in development and production |

## 2. Data model (PostgreSQL)

PostgreSQL holds structure and security state, **never file contents or file names**. Anything personal is encrypted in the browser before it arrives, or hashed. A stolen dump shows how many files exist and roughly how big they are, nothing more.

Column lists are **(proposed)** detail on top of the original table list. All ids are UUIDv4 unless noted. All timestamps are `timestamptz` (UTC). `bytea` holds ciphertext.

```mermaid
erDiagram
  OWNER ||--o{ WEBAUTHN_CREDENTIAL : has
  OWNER ||--o{ DEVICE : has
  DEVICE ||--o{ SESSION : opens
  DEVICE ||--o{ DEVICE_APPROVAL : requests
  OWNER ||--o{ RECOVERY_CODE : has
  STORAGE_ACCOUNT ||--o{ PIECE : stores
  FOLDER ||--o{ FOLDER : contains
  FOLDER ||--o{ FILE : contains
  FOLDER |o--o| STORAGE_RULE : "may set"
  FILE |o--o| STORAGE_RULE : "may set"
  STORAGE_ACCOUNT |o--o{ STORAGE_RULE : "chosen in"
  FILE ||--o{ SEGMENT : "split into"
  SEGMENT ||--o{ PIECE : "erasure-coded into"
  FILE ||--o{ SHARE_LINK : "shared by"
  SHARE_LINK ||--o{ SHARE_ACCESS : logs
  UPLOAD_SESSION ||--o| FILE : creates
  MOVE_JOB ||--o{ MOVE_TASK : "one for each file"
  FILE ||--o{ MOVE_TASK : "moved by"
  AUDIT_EVENT ||--o| ALERT : "may have one"
  ALERT ||--o{ ALERT_DELIVERY : "goes out as"
  ALERT_CHANNEL ||--o{ ALERT_DELIVERY : sends
```

| Table | Key columns | Protection |
| --- | --- | --- |
| `owner` (exactly one row) | `email`, `password_hash`, `setup_finished_at` (null = the setup may start again), `totp_secret_enc`, `totp_last_step` (the newest 30 seconds from which a code was used), `wrong_codes` (in a row, with the right password), `wrong_code_times` (when wrong codes came with the right password, at most 10: the limit for the whole account, D39), `always_ask_code`, `vault_key_wrapped_by_kek`, `vault_key_wrapped_by_recovery`, `argon2_salt`, `argon2_params` (jsonb), `vault_key_fingerprint`, `recovery_kit_verified_at`, `must_change_password`, `alerts_seen_up_to` (the number of an entry: every alert up to it was seen) | Argon2id hash; TOTP secret envelope-encrypted; vault key wrapped in the browser |
| `webauthn_credential` | `credential_id`, `public_key`, `sign_count`, `transports`, `name` ("MacBook Pro (Touch ID)", "YubiKey 5C NFC"), `kind` (passkey or security key), `created_at`, `last_used_at` | Public keys only |
| `recovery_code` | `code_hash`, `used_at` | Argon2id hash, one salt for the whole set; 10 per set; a new set replaces the old one |
| `device` | `name` ("Chrome · Windows 11"), `kind` (browser or phone app), `token_hash`, `trusted_until`, `is_approver`, `push_subscription` (jsonb), `last_ip`, `last_country`, `last_seen_at` | Token stored as a hash |
| `session` | `token_hash`, `device_id`, `ip`, `country`, `auth_method` (passkey, security key, password+totp, recovery code), `created_at`, `expires_at`, `last_active_at`, `last_step_up_at`, `revoked_at` | SHA-256 hash of the token; the cookie holds the only copy. Deleted 90 days after `expires_at` (D39) |
| `device_approval` | `device_id`, `number` (10–99), `candidates` (int[3]), `ip`, `country`, `user_agent`, `expires_at` (+2 min), `result` (pending, approved, denied, wrong, expired) | Short-lived |
| `login_attempt` | `starts_at` (a quarter of an hour), `ip` (null = the addresses without a place in the log), `method`, `result`, `reason`, `tries` | One row for each quarter of an hour, address and kind of try, and its number grows (D39). Deleted after 90 days |
| `ip_lockout` | `ip`, `tries` (since the last lock), `locks` (so many in a row), `last_try_at`, `locked_until` | Counted before the calculation (D39). Deleted after 2 days |
| `logged_ip` | `ip`, `own_entry_at`, `blocked_entry_at`, `joint_at`, `seen_at` | What the log already said about an address: who has one of the 20 places (D39). Deleted after 2 days |
| `joint_entry` (exactly one row) | `told_at`, `addresses`, `tries` | What the next joint entry has to say (D39) |
| `ip_ban` (feature 7) | `ip` or `cidr`, `reason`, `until` (null = permanent), `created_at` | Pruned after 90 days unless permanent |
| `storage_account` | `code` (G1, M2…), `provider` (gdrive, mega, s4), `name` ("Drive · Pool A"), `role` (the label: pool or primary), `email_masked`, `plan` (free or paid), `quota_total`, `quota_used`, `cap_bytes` ("use at most"), `priority` (int, inside its own group), `accepting` (bool), `status` (healthy, reconnect_needed, downloads_paused, not_answering, changing, removing, gone), `credentials_enc`, `remote_root_id`, `last_check_at`, `last_error`, `owner_signed_in_at` (for the MEGA reminder) | Credentials envelope-encrypted with the server key |
| `storage_policy` (one row) **(proposed)** | `default_mode` (how normal files are kept: 3 pieces or 2 copies), `ordering` (priority, most free space, take turns), `read_other_on_limit` (bool), `small_repair` (bool) | Plain settings. The safety rule is fixed in the engine; it is not a setting |
| `folder` | `parent_id` (null = vault root), `name_enc`, `rule_id` (null = inherit), `passkey_to_open`, `hide_from_recent`, `starred`, `created_at`, `deleted_at` | Name encrypted in the browser |
| `folder_closure` **(proposed)** | `ancestor_id`, `descendant_id`, `depth` | Makes "everything under this folder" one query (or use `ltree`) |
| `storage_rule` | `way` (normal, pool_only, primary_only, one_account), `account_id` and `backup` (both only for one_account), `applies_to_children` (folders only) | The choice of one folder or one file. Inherited down the tree unless a child sets its own |
| `file` | `folder_id`, `name_enc`, `padded_size` (ciphertext bytes), `chunk_count`, `segment_count`, `wrapped_file_key`, `manifest_enc` (jsonb or bytea), `rule_id` (null = follow the folder), `starred`, `created_at`, `modified_at`, `deleted_at`, `deleted_by` | Name and file key encrypted in the browser |
| `segment` | `file_id`, `index`, `size`, `sha256`, `mode` (3 pieces, 2 copies, 1 copy), `layout` (1, see §5) | Ciphertext only |
| `piece` | `segment_id`, `index` (0–2), `account_id`, `remote_id`, `remote_name` (random), `size`, `sha256`, `verified_at`, `state` (writing, stored, bad, deleted) | Random remote names. A unique index refuses two `stored` parts of one segment on the same account |
| `upload_session` | `folder_id`, `name_enc`, `wrapped_file_key`, `size`, `chunk_count`, `received` (bitmap), `choice` (null = follow the folder), `places` (the planned accounts), `reserved_bytes`, `expires_at` (+24 h), `state` | Cleared when done |
| `move_job` **(proposed)** | `kind` (choice, folder move, normal setting, label, removal, repair), `account_id` or `folder_id`, `options` (what a repair may use, the new home for chosen files), `state` (running, paused, waiting for room, done), `files_done`, `files_total`, `bytes_done`, `bytes_total` | One row for each change or repair |
| `move_task` | `job_id`, `file_id`, `new_places`, `progress`, `state` (waiting, writing, checked, switched, done, failed), `error` | One row for each file; cleared when done |
| `share_link` | `file_id` (or `folder_id`), `token_hash`, `wrapped_key_for_share`, `name_enc_for_share`, `password_verifier`, `expires_at`, `max_downloads`, `downloads`, `views`, `view_only`, `require_email`, `email_hash`, `alert_on_open`, `watermark`, `wrong_tries`, `locked`, `revoked_at` | The decryption key lives only in the link's `#` part |
| `share_access` | `share_id`, `kind` (open, password ok, wrong password, download, view, blocked), `ip`, `country`, `city`, `user_agent`, `created_at` | Feeds the access log and alerts |
| `share_defaults` (one row) **(proposed)** | `strict` (password + end date required), `default_expiry`, `default_max_downloads`, `alert_on_open`, `lock_after_wrong` (5), `require_email` | Plain settings |
| `api_key` | `name`, `key_hash`, `scopes` (e.g. upload only), `folder_id`, `ip_allowlist` (cidr[]), `expires_at`, `last_used_at`, `last_used_ip` | Shown once, stored as a hash |
| `alert` | `audit_seq` | One row for each entry that must be told (D38). Only the number, without a key to `audit_event`. Stays forever, because the log shows "Alerted" |
| `alert_channel` | `kind` (email, push, telegram, webhook; each only once), `enabled`, `verified_at`. Later `target_enc` (feature 17) | The address for email is the one in `owner`. Secrets of the other channels envelope-encrypted |
| `alert_rule` | `name` of the switch, `enabled` | Plain. Which kind of event belongs to which switch, and what has none, stands in `events.py` |
| `alert_delivery` | `audit_seq`, `channel_id`, `attempts`, `next_try_at`, `delivered_at` (null = it waits), `sent_as` (the first number in the same email), `latency_ms` | One row for each alert and channel. Drives the "Alert delivery" card |
| `timed_job` | `name`, `last_run_at`, `running_until`, `run` (counts up), `failures` (in a row), `next_try_at` | One row for each timed job. Decides who may start it |
| `audit_event` | `seq` (1, 2, 3, without a gap; no bigserial), `format` (how the hash was calculated), `at`, `kind`, `actor` (owner, api key, share recipient, system, or `unknown`: somebody who is not signed in), `device`, `ip`, `country`, `result` (ok, allowed, approved, blocked, failed), `details` (jsonb, no names or secrets), `prev_hash`, `hash` | INSERT-only role + trigger; hash chain; stays forever |
| `audit_head` (exactly one row) | `seq`, `hash` of the newest entry | The check notices missing entries at the end. The row lock on it gives each entry its number |
| `audit_signature` **(proposed)** | `seq_upto`, `hash`, `signature` (Ed25519), `signed_at`, `emailed_at` | Weekly signed head hash |
| `recent_event` | `at`, `blob_enc` | Encrypted in the browser with the history key |
| `bin_settings` (one row) **(proposed)** | `retention_days` (7, 30 or 90; default 30), `passkey_to_delete_forever`, `mass_delete_guard`, `empty_provider_trash` | Plain settings |
| `security_settings` (one row) **(proposed)** | `allowed_countries` (text[], default `{LK}`), `block_tor_vpn`, `lockout_steps`, `require_device_approval`, `require_passkey`, `tripwire`, `step_up_risky`, `session_hours` (4, 12 or 24; default 12), `idle_lock_minutes` (5, 15 or 60; default 15) | Plain settings. The table comes with feature 7, and the columns for countries and Tor only with these checks (D39) |

Note: the build plan's feature 2 says "the `users` table". The canonical name is **`owner`** (single row), as above.

## 3. API surface

All routes live under `/api/v1`, use JSON, and need a signed-in session cookie plus a CSRF header unless they're marked **public**.

- **step-up** = a passkey assertion within the last 5 minutes.
- **folder-passkey** = an extra passkey check for folders with "Passkey to open".
- One WebSocket, `/api/v1/ws`, pushes live events. It only sends, it needs a full session, and it takes only the exact `PUBLIC_ORIGIN`. At most 20 pages at the same time. What it says, and why it closes: `05-frontend.md` §4.
- A request is at most 64 KB long, otherwise `413 too_large`. This holds for every route, also when a request does not say its size. The chunks of an upload get a larger limit of their own (D39).
- A request with the header `X-No-Click: 1` is no click: it does not make the session longer. The page sends it with everything that it loads by itself (D38).

### 3.1 First run and sign-in

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /setup` | public | Is the setup still open? So the page knows if it shows the setup or the sign-in (D36) |
| `GET /auth/tries` | public | How many tries this address has left, and how long the lock lasts: the next one, or the rest of this one (D39) |
| `POST /setup` | public, until the first code from the app is confirmed (D36) | Create the owner: email and password. Counts like a wrong try (D39). An address that no email can go out to gets 422 (D38). Started again, it replaces the unfinished owner and ends its session. Later also the first passkey (feature 7), the wrapped vault key and its Argon2id params (feature 9), and the trusted first device (feature 8) |
| `POST /auth/passkey/options` | public | WebAuthn challenge |
| `POST /auth/passkey/verify` | public | Verify the assertion → next step (device approval or session) |
| `POST /auth/password` | public | Email, password **and** TOTP code together (Q12). Every "no" is the same `401 wrong_sign_in`, with the tries that are left. A locked address gets `423 locked` with the time, without a calculation (D39). The tripwire fires on the 3rd wrong code in a row with the correct password. After it, the answer says `next: new_password` |
| `POST /auth/recovery-code` | public | The same with one recovery code instead of the code from the app. Later also instead of the phone approval. It always needs the password |
| `POST /auth/device/request` | public (after step 1) | Create a pending approval; returns the 2-digit number and expiry |
| `GET /devices/approvals/{id}` **(proposed)** | trusted-device session | Details for the phone screen (device, location, IP, candidates) |
| `POST /devices/{id}/approve` | trusted-device session + passkey | Approve with the picked number |
| `POST /devices/{id}/deny` **(proposed)** | trusted-device session | "No, it's not me — block it" |
| `POST /auth/step-up` | session | Fresh passkey assertion → sets `last_step_up_at` |
| `POST /auth/logout` | session | Sign out this session |
| `GET /sessions` | session | Signed-in devices list, each with its `ip` |
| `DELETE /sessions/{id}` | session | Sign out one device |
| `POST /sessions/revoke-others` **(proposed)** | step-up | "Sign out other devices" |
| `POST /vault/lock-everywhere` **(proposed)** | session | Broadcast `vault.lock_everywhere` to every open browser |

### 3.2 Vault keys

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /vault` | session | Wrapped vault key + Argon2id salt and params + fingerprint (never a usable key) |
| `PUT /vault` | step-up | Save re-wrapped keys after a passphrase change or vault key rotation |
| `POST /vault/recovery` | public, rate-limited | Fetch the recovery-wrapped vault key to unlock with the recovery key |
| `POST /vault/recovery-kit/verified` **(proposed)** | session | Record that the browser verified the recovery kit (for the security score) |
| `POST /vault/recovery-kit/downloaded` **(proposed)** | step-up | Audit and alert "recovery kit downloaded" |

### 3.3 Cloud accounts and placement

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /accounts` | session | Every account: code, provider, name, `role`, plan, used and total, cap, room left, priority, status |
| `PUT /accounts/google/client` **(proposed)** | step-up | Save the owner's Google OAuth client ID and secret (one-time) |
| `POST /accounts/google/start` | step-up | Body: `role` for the new account. Returns the Google auth URL (`drive.file`, offline, state + PKCE) |
| `GET /accounts/google/callback` | state-bound | OAuth callback → checks → saves the account |
| `POST /accounts/mega` | step-up | `role`, and MEGA email + password + 2FA code, or S4 access key, secret, endpoint and bucket |
| `PATCH /accounts/{id}` | step-up | Name, cap, accepting new files, `role`. A new `role` answers `409 pool_too_small` or `409 no_room` with numbers, or the id of the move job |
| `PUT /accounts/order` **(proposed)** | step-up | Drag-to-reorder priority, inside each group |
| `POST /accounts/{id}/preview` **(proposed)** | session | "What happens if I make it primary, put it into the pool, remove it, or call it gone?" The GB that move, what is missing, and the files that change or are lost (ids with encrypted names). Changes nothing |
| `POST /accounts/{id}/gone` **(proposed)** | step-up | Start the repair: what it may use, and the new home for files chosen for this account |
| `POST /accounts/{id}/owner-signed-in` **(proposed)** | session | "I signed in" on the MEGA reminder |
| `POST /accounts/{id}/check` | session | Test sign-in, write and limits now |
| `POST /accounts/{id}/reconnect` **(proposed)** | step-up | Re-run Google OAuth or MEGA login |
| `DELETE /accounts/{id}` | step-up | Move what it holds first, then disconnect. For a primary account the body names the new home for its chosen files. `409` as for `PATCH` |
| `GET /storage/policy`, `PUT /storage/policy` **(proposed)** | session / step-up | How normal files are kept, which account fills first, read other pieces on a download limit, small repair. A new way to keep normal files moves the saved ones too: `409 no_room`, or the id of the move job |
| `POST /storage/preview` **(proposed)** | session | Sizes and a choice in; the place on each account, the space, the safety text and the missing room out. Changes nothing |
| `GET /moves` **(proposed)** | session | Moves and repairs with progress, and the files that wait, failed or are lost |
| `POST /moves/{id}/pause`, `POST /moves/{id}/resume` **(proposed)** | session | Pause a move, and go on |
| `GET /integrity`, `POST /integrity/run` **(proposed)** | session | Last and next run, mismatches; run now |

### 3.4 Folders and files

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /folders/{id}/children` | session (+ folder-passkey) | Encrypted names, sizes, chips, state; `id=root` for the vault top level |
| `GET /folders/tree` **(proposed)** | session | All folder ids, parents and encrypted names (sidebar tree, New folder picker, client-side search index) |
| `POST /folders` | session | Create: parent, encrypted name, rule (inherit, or its own `way`, `account_id`, `backup`), flags |
| `PATCH /folders/{id}` | session, or step-up when parts must move | Rename (new encrypted name), move (409 if into itself or a descendant, `409 no_room` if its files don't fit under the new rule), star, flags |
| `PUT /folders/{id}/rule` | step-up | `way`, `account_id`, `backup`, `applies_to_children`, or `follow` to drop the folder's own rule. `409 no_room`, or the id of the move job |
| `PUT /files/{id}/rule` **(proposed)** | step-up | "Change where it lives": the same body, without `applies_to_children` |
| `DELETE /folders/{id}` **(proposed)** | session | To the bin (whole subtree) |
| `POST /uploads` | session | Open a resumable upload, with an optional choice (none = follow the folder); returns the id and chunk size; `409 no_place` with the reason if it can't be placed |
| `GET /uploads` **(proposed)** | session | Unfinished uploads (for resume after a refresh) |
| `GET /uploads/{id}` | session | Chunks received so far |
| `PUT /uploads/{id}/chunks/{n}` | session | Binary body ≤ 4 MiB + overhead, header `X-Chunk-SHA256`; idempotent |
| `POST /uploads/{id}/complete` | session | Finalize; segments go to `distribute_segment` |
| `DELETE /uploads/{id}` **(proposed)** | session | Cancel |
| `GET /files/{id}/manifest` | session (+ folder-passkey) | Wrapped file key, encrypted name, chunk count, segment and piece info |
| `GET /files/{id}/segments/{n}` | session (+ folder-passkey) | Streams the encrypted chunks of one segment, put together from its pieces; supports `Range` |
| `PATCH /files/{id}` | session, or step-up when parts must move | Rename, move (`409 no_room` if it doesn't fit under the new folder's rule), star |
| `DELETE /files/{id}` | session | To the bin (mass-delete guard applies) |

### 3.5 Recent, Starred, Recycle bin

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /recent` | session | Encrypted history blobs, newest first (paged) |
| `POST /recent` **(proposed)** | session | Append one encrypted entry |
| `DELETE /recent` **(proposed)** | session | Clear history |
| `GET /starred` | session | Starred files and folders |
| `GET /bin` | session | Deleted items with "erased in" |
| `POST /bin/{id}/restore`, `POST /bin/restore-all` **(proposed)** | session | Restore |
| `DELETE /bin/{id}`, `DELETE /bin` | step-up | Erase forever (crypto-shred) |
| `GET /bin/settings`, `PUT /bin/settings` **(proposed)** | session / step-up | Retention, passkey to delete forever, mass-delete guard, empty provider trash |
| `GET /bin/erased-summary` **(proposed)** | session | "Erased in the last 30 days" card |

### 3.6 Shared links

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `POST /shares` | step-up | Create: file, key wrapped for the share, encrypted name, password verifier, expiry, max downloads, view only, require email, alert on open, watermark |
| `GET /shares` | session | All links with status and usage |
| `PATCH /shares/{id}` | step-up | Edit settings, renew |
| `DELETE /shares/{id}`, `POST /shares/revoke-all` **(proposed)** | session | Revoke |
| `GET /shares/{id}/access` **(proposed)** | session | Per-link access log; also an export |
| `GET /shares/defaults`, `PUT /shares/defaults` **(proposed)** | session / step-up | Defaults for new links |
| `GET /s/{token}` | public | Recipient: link metadata (needs password? needs email? expiry, downloads left) |
| `POST /s/{token}/email-code` **(proposed)** | public, rate-limited | Send the one-time code for "Recipient confirms email" |
| `POST /s/{token}/unlock` | public, rate-limited | Password proof (and email code) → wrapped key + encrypted name + manifest; locks after 5 wrong |
| `GET /s/{token}/segments/{n}` | public (unlocked) | Ciphertext with `Range`; enforces expiry, limit, view-only |

### 3.7 Security, alerts, audit

| Method and path | Auth | Purpose |
| --- | --- | --- |
| `GET /security`, `PUT /security` | session / step-up | `GET` says only what is true today: how many recovery codes are left, how many tries until a lock, and how long the locks last (D39). `PUT` comes with feature 7. Each later feature adds its own: device approval, passkey required, tripwire, step-up, session length, idle lock. Countries and Tor only with their checks |
| `GET /security/score` **(proposed)** | session | Score and "things left to fix" |
| `POST /security/passkeys`, `DELETE /security/passkeys/{id}` | step-up | Add or remove a passkey or security key (removal refused if it is the last strong factor) |
| `POST /security/totp` | step-up; the unfinished owner without it (D36) | Start setup: returns the QR `otpauth://` URI and text key |
| `POST /security/totp/confirm` | session (during setup) | Confirm with the first code → enabled, and the first-time setup is finished; returns 10 recovery codes once |
| `DELETE /security/totp` | step-up | Remove (refused without a passkey) |
| `POST /security/backup-codes` | step-up | Regenerate the 10 recovery codes (old set cancelled) |
| `PUT /security/password` | step-up; after the tripwire the session that must choose a new one (D36) | Change the owner password. The new one must be different |
| `GET /security/bans`, `POST /security/bans`, `DELETE /security/bans/{id}` **(proposed)** | session / step-up | Ban list ("Ban IP", "Block IP permanently", "Manage ban list"). From feature 7 on, because it needs step-up (D39) |
| `GET /alerts/unseen`, `PUT /alerts/seen` | session | How many alerts the owner has not seen: for the bell and the side menu. And "seen up to this number", which never goes back |
| `GET /alerts/channels`, `PUT /alerts/channels` | session / step-up | Email, push, Telegram, webhook. `PUT` from feature 7 on. A change sends an alert itself, the way it was set before |
| `POST /alerts/test` | session | "Send test alert". Leaves an entry and goes the same way as a real one. One a minute and 10 in 24 hours, otherwise `429 too_many_tests` |
| `GET /alerts/rules`, `PUT /alerts/rules` | session / step-up | The "Alert me when" switches. `PUT` from feature 7 on, with the same rule |
| `GET /alerts/delivery` **(proposed)** | session | Delivery stats (last 24 h), feature 17 |
| `GET /activity/summary` **(proposed)** | session | Blocked attempts per day (7 days), top blocked sources |
| `GET /audit` | session | The newest first, in pages by number (`before`, `limit`). Filter by `group` (sign-ins, blocked, keys and settings; features 12 and 16 add files and sharing) and `since`. Each entry says if its alert waits, was sent, or if it has none. `ip` finds everything from one address (D39). The search by device comes with feature 8, by file id with feature 12 |
| `POST /audit/verify` | session | Walk the chain in parts; report the first break |
| `GET /audit/export` | step-up | Signed log export |
| `GET /api-keys`, `POST /api-keys`, `DELETE /api-keys/{id}` **(proposed)** | session / step-up | Scoped API keys (shown once) |

### 3.8 Ops (internal network only)

- `GET /healthz`
- `GET /metrics`

FastAPI builds the OpenAPI schema from these routes and their Pydantic models. The frontend's TypeScript client is **generated** from it, never written by hand.

### 3.9 Reusable dependencies

| Dependency | Checks |
| --- | --- |
| `counted_try(parts, ip, method)` | Used inside the route, not as a dependency, because a request with a wrong form must not cost a try. Is this address locked? Otherwise the try counts, and it gets its place in the line of the passwords. For everything that calculates before anybody is signed in (D39). A ban comes with feature 7, country and Tor later |
| `VisitorIp` | The address of the visitor, in the form in which it counts |
| `current_session` | Valid cookie session, not revoked, not idle-expired; CSRF on writes; setup finished, and no new password needed (D36) |
| `require_step_up` (`require_recent_passkey`) | `last_step_up_at` within 5 min, else `403 {"code":"step_up_required"}` |
| `require_folder_passkey` | For folders (and their descendants) with "Passkey to open": a recent passkey assertion |
| `rate_limit(key, n, window)` | Redis sliding window, for public routes that sign nobody in, like the shares (feature 16). Signing in counts in PostgreSQL (D39) |
| `trusted_device` | The session's device is a trusted approver (phone routes) |

The **vault lock state is browser-only.** The server cannot know whether the vault is unlocked. What it guards is the session, step-up and folder passkeys. The original "vault unlocked" dependency idea is dropped; see `11-open-questions.md`.

## 4. Storage providers and placement

Every cloud sits behind one adapter interface. The rest of the backend never knows whether a piece lives on Google or MEGA, and a new provider can be added without touching upload or download code.

```python
class StorageAdapter(Protocol):
    async def put(self, name: str, data: AsyncIterator[bytes], size: int) -> str: ...  # returns remote id
    async def get(self, remote_id: str, byte_range: tuple[int, int] | None = None) -> AsyncIterator[bytes]: ...
    async def delete(self, remote_id: str) -> None: ...
    async def quota(self) -> Quota: ...        # used, total, plan (free or paid)
    async def check(self) -> Health: ...       # sign-in valid, can write, limits hit
```

| Adapter | Connects with | Notes |
| --- | --- | --- |
| **Local fake** (dev and tests) | A folder on disk | Built first (feature 11); also used in tests to simulate failures, quotas and download limits |
| **Google Drive** | OAuth sign-in, `drive.file` scope | Resumable uploads into an app-created folder. Refresh tokens envelope-encrypted. Free accounts detected from the 15 GB quota |
| **MEGA account** | Email, password, 2FA code, entered once | Logs in, keeps only the session, discards the password. Download-limit errors mark the account "downloads paused" with back-off |
| **MEGA S4** | Access key, secret, endpoint, bucket | Plain S3 API; keys limited to one bucket. Pro plans only |

### 4.1 Labels and choices

Every account has a **label**, saved as `role`: `pool` (the storage pool, filled by itself) or `primary` (kept apart). Every file has a **choice**: one of these ways.

| `way` | Kept as | Allowed accounts |
| --- | --- | --- |
| `normal` | 3 pieces. Or 2 full copies (one Google, one MEGA), if `default_mode` says so | Storage pool first. A primary account only when the pool can't take all parts |
| `pool_only` | The same as `normal` | Storage pool |
| `primary_only` | 2 full copies | 2 different primary accounts |
| `one_account`, backup on | 1 full copy and 1 backup copy | The chosen account. The backup goes to the storage pool |
| `one_account`, backup off | 1 full copy | The chosen account. The only case where a closed account loses a file |

**Which choice counts:** the file's own; if none, the nearest folder above it with its own rule (a rule with `applies_to_children` off counts only for files directly in that folder); if none, `normal`.

### 4.2 The placement engine: one function for every place

`plan_places` decides every place: for the preview, uploads, moves, label changes, removals and repairs. It touches no network and no database.

```python
def plan_places(
    size: int,                 # encrypted size of the file
    choice: Choice,            # way, account, backup
    accounts: list[Account],   # label, company, room, state, order
    settings: Settings,        # 3 pieces or 2 copies, which account fills first
    current: Places | None = None,              # where the parts are now (moves and repairs)
    leave: frozenset[AccountId] = frozenset(),  # accounts that must be emptied
) -> Places | NoPlace: ...
```

1. Work out the parts: how many, and how big. A piece is half of the file, a copy is the whole file.
2. Keep parts that are already in a right place. A part on an account that is not answering counts as in its place until the owner says the account is gone.
3. For the other parts, drop accounts that can't take a new one: not answering, not accepting new files, being changed or removed, in `leave`, without enough room, or closed for new parts by the caller.
4. Order the rest. For `normal`, the storage pool comes first, then the primary accounts. Inside each group `ordering` counts.
5. Place the parts one by one. **Each goes to an account with no other part of this file, and at most one part goes to MEGA** (S4 counts as MEGA). A backup or second copy goes to the other company first, if there is room.
6. All placed: return the plan. If not: return `NoPlace` with the reason, and nothing is saved. A chosen account is never replaced by another one.

**Room** on an account is the smaller of "use at most" minus what Enclave stores there, and the free space the provider reports. Room that running uploads have reserved is taken off.

**Changes** (a folder's or file's choice, `default_mode`, a label, a removal, a repair) run as one `move_job` with a `move_task` for each file: plan everything first, write the new parts, check them, switch in one database step, and **only then** erase the old ones. See `03-architecture.md` §3.5.

**The guard.** The storage pool must always be able to hold a normal file on its own. With 3 pieces that means at least 3 accounts, and all MEGA accounts together count as one. A label change or removal that breaks this is refused with `pool_too_small`, and one without enough room with `no_room`. In a label change or removal, normal files never go to a primary account.

**An account that stops answering** is marked `not_answering` after 3 failures in about 20 minutes. New files skip it and saved files open from their other parts. Nothing is moved until the owner starts the repair (`03-architecture.md` §3.8).

**Reading.** With 3 pieces, read the two on Google first, and MEGA only when it is needed, because MEGA limits downloads. If one fails, use the third at once. With copies, read the chosen account first, then the backup.

The full rules, with every special case and the reasons, are in `docs/2026-12-28-main-pool-design.md`, sections 5 to 9. This section is the short version. If the two ever differ, ask the owner.

## 5. Uploads, downloads, large files

- **Sizes.**
  - Chunk = 4 MiB of ciphertext (the unit the browser encrypts).
  - Segment = up to 1 GiB, or 256 chunks (the unit split into pieces).
  - With 3 pieces, each piece is about half a segment, small enough for free accounts.
- **Piece layout 1.** The server cuts each encrypted chunk into two halves of 2 MiB and works out a third part from them (zfec, 2 of 3). Piece 1 is all the first halves in order, piece 2 all the second halves, piece 3 all the third parts. If the last chunk has an odd size, one zero byte is added. A full copy is the chunks as they are.
  - Any chunk can be read with one small range from two pieces, so nobody rebuilds a whole segment to play the middle of a video.
  - It can't be changed later without moving every file. So it has a number (`segment.layout`), and fixed test examples come before the first real upload.
- **Upload.** `POST /uploads` registers the file, plans its place once for the whole file and reserves the room. The reservation ends when the file is stored, or when the upload is cancelled or expires. The browser then sends chunks with `PUT /uploads/{id}/chunks/{n}`, each with its SHA-256, which the server checks.
  - When a segment is complete, `distribute_segment` makes its pieces while it sends them (or sends it whole as copies), in parallel, to the reserved accounts.
  - The segment waits in a **capped spool** on local disk (5 GB at most). It is ciphertext only and is wiped once all pieces are verified. When the spool is full, the server asks the browser to wait.
  - If an account stops during an upload, the parts that are not stored yet go to the next allowed account. A chosen account is never replaced: that upload waits under "Needs your choice".
- **Resume.** `GET /uploads/{id}` lists the chunks already received, so the browser sends only the rest. Unfinished uploads expire after 24 hours.
- **Download and streaming.** `GET /files/{id}/segments/{n}` reads only the chunks that are asked for, puts them together and streams ciphertext with HTTP Range support. The browser decrypts chunk by chunk in its service worker.
- **Limits.**
  - No overall file-size cap (9Drive's 5 GB limit is gone).
  - Each request is at most 64 KB long. The chunks get a limit of their own, 4 MiB plus overhead (D39).
  - Concurrent uploads per account are capped.
  - Google's daily per-account upload limit is spread across accounts by the scheduler.
  - Memory (targets, to measure): at most 32 MiB of file data for each job, and all Enclave containers under 1 GB while one upload and one repair run. No code loads a whole file or segment into memory.
- **Overhead.** 3 pieces take 1.5× the file size; 2 full copies take 2×; one copy without a backup takes 1×.

## 6. Background jobs (Taskiq worker)

| Job | When | What it does |
| --- | --- | --- |
| `distribute_segment` | Each completed upload segment | Make the pieces (or copies), upload them in parallel to the reserved accounts, verify, wipe the spool |
| `move_to_rule` | After any change that moves files, and in a repair | One job for all moves and repairs: write the new parts, verify, switch, then erase the old parts. Goes on by itself after a restart |
| `integrity_check` | Weekly, Sunday 02:00 (owner's timezone) | Re-hash every piece against its stored SHA-256. **Small repair:** make a bad piece again on the same account from the others, or a bad copy from the other copy (`small_repair` setting). A bad only copy goes on the list of lost files, with an alert |
| `refresh_credentials` | Hourly | Refresh Google tokens, check MEGA sessions, warn 3 days before anything expires ("Reconnect in 3 d") |
| `sync_quotas` | Hourly | Read each account's used and total space; flag accounts near their cap; count failures and mark an account that doesn't answer |
| `remind_owner` **(proposed)** | Daily | Accounts that are not answering, files that wait for a repair, and every 2 months "Sign in to MEGA yourself" |
| `purge_bin` | Daily | Crypto-shred and erase items past retention, then empty provider trash. Try again to erase old parts that could not be erased after a move |
| `close_shares` | Every 5 minutes | Close expired links and links that hit their download limit |
| `write_joint_entry` | Every 5 minutes | Write the joint entry of the log, if something is not told yet and the last one is an hour old (D39) |
| `delete_old_rows` | Daily, 04:00 | Call the function in the database that deletes what is old enough (D39), again and again, until nothing old is left. Each call is saved by itself |
| `refresh_blocklists` (later) | Daily | Update the GeoLite2 database and the Tor exit list. Only with these checks, before anybody else can reach Enclave (D39) |
| `sign_audit` | Weekly | Sign the newest audit hash (Ed25519) and email it |
| `clean_uploads` | Hourly | Remove unfinished uploads older than 24 hours and their spool files |
| `deliver_alerts` | After each new entry in the log (Redis says "look now"), and every 5 seconds | Send everything that waits and is due. Wrong sign-ins are collected. Try again after 1, 2, 5, 10, then every 15 minutes; record delivery (D38) |
| `look_for_left_jobs` | Every minute | Put an empty job into the queue. Only then the broker looks for jobs that a killed worker left behind |
| `daily_digest` **(proposed)** | 08:00 owner time, if enabled | Summary email |

At most 2 storage jobs run at once. Uploads come first, then repairs, then other moves.

**Timed jobs** (D38). The worker has a clock, and the table `timed_job` remembers each last run. So a job that was missed runs once when the PC is back. The database decides who starts a job. While it works, its row says "running until", and this time moves on. When the worker is killed, that time ends and the job starts again. Each job has a longest time. A job that failed is tried again after 5, 15, then every 60 minutes, and the second failure in a row makes one alert.

**Jobs in the queue** come with `RedisStreamBroker`, without a result store (it would read pickle). A job is stopped after 100 seconds, because after 120 it would start a second time next to itself. When it fails, it does not come again: what is still to do stands in the database. So long work is cut into short jobs, or it runs as a timed job.

## 7. Alerts and audit implementation

- One function, `record_event(kind, …)`, writes the `audit_event` row in the **same transaction** as the action, computing `hash = SHA-256(prev_hash || canonical_json(event))` under a row lock on the chain head (`audit_head`). It is always the last step of a request: first `owner`, then `session`, then the counts of D39 (`ip_lockout`, `logged_ip`, `joint_entry`, `login_attempt`), then the log. So nobody waits for each other for ever, and the log is locked only for a moment.
- **The alert is saved in the same SQL command as its entry** (D38), if its kind is always told or its switch is on, and only after the setup. So it can't get lost, and a refused sign-in takes as long as the one that fires the tripwire. After the commit, the server tells Redis "look now" and the open pages "there is something new". No request waits for that, and nothing is lost when it fails.
- One request writes one entry. The third wrong code in a row is one entry `tripwire_fired`, not two. So it takes the same commands and the same time as every other "no".
- **What somebody leaves behind who is not signed in** goes through one function, `leave_trace` (D39). It decides if the log gets an entry of its own, a joint one, or none, and it sends the same commands each time. The conditions stand inside them.
- The DB role `enclave_app` has `INSERT` and `SELECT` on `audit_event`, but no `UPDATE`/`DELETE`. A `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger raises as a second guard. Migrations run as `enclave_migrate`.
- `POST /audit/verify` recomputes the chain and returns `{ok, checked, first_break_seq?}`.
- Weekly, `sign_audit` signs `(seq, hash)` with the Ed25519 key from `secrets/` and emails it.

## 8. Configuration and secrets (proposed names)

Settings come from `pydantic-settings`. Secrets are read from **files** mounted by Docker secrets, never from environment variables.

| Setting | Source | Notes |
| --- | --- | --- |
| `PUBLIC_ORIGIN` | env | e.g. `https://drive.yourdomain.com`. The live line takes only exactly this one, with the port. In dev it is made from the ports in `.env` |
| `WEBAUTHN_RP_ID` | env | e.g. `drive.yourdomain.com` (`localhost` in dev) |
| `db_app_url` | secret file | asyncpg URL for `enclave_app` |
| `db_migrate_url` | secret file | For `enclave_migrate` |
| `redis_url` | secret file | With a password. For `api`, `worker` and `redis` |
| `server_master_key` | secret file | 32 random bytes; wraps per-credential data keys |
| `audit_signing_key` | secret file | Ed25519 private key |
| `vapid_private_key`, `VAPID_PUBLIC_KEY` | secret file / env | Web Push |
| `smtp_url` | secret file | Only for `worker`. Mailpit in dev |
| `maxmind_license_key` | secret file | GeoLite2 downloads. Not needed yet: only with the country check (D39) |
| `SPOOL_DIR`, `SPOOL_MAX_BYTES` | env | Capped upload spool (5 GB) |
| `OWNER_TIMEZONE` | env | `Asia/Colombo` (the times in emails, job schedules, digest time) |

The Google OAuth client ID and secret are entered in the UI (AddAccount, step A) and stored envelope-encrypted in the DB.

## 9. Package layout (`api/`)

```text
api/
├── Dockerfile            # dev and prod targets, non-root user
├── pyproject.toml        # uv-managed; ruff, mypy --strict, pytest settings
├── uv.lock
├── alembic/              # migrations
├── src/enclave/
│   ├── main.py           # app factory, middleware, routers
│   ├── config.py         # pydantic-settings; secrets read from files
│   ├── db.py             # async engine, session dependency
│   ├── deps.py           # current_session, require_step_up, rate_limit
│   ├── ip.py             # who may tell the address of a visitor, and the form in which it counts
│   ├── body_limit.py     # how long a request may be
│   ├── chain.py          # what an entry of the log is, its hash, and the walk through the chain (no database)
│   ├── events.py         # every kind of event, and record_event (the entry and its alert, in one command)
│   ├── alert_tables.py   # the tables of the alerts. Not in alerts/, because events.py writes them
│   ├── jobs.py           # which jobs exist, when each ran, and how often it failed in a row
│   ├── waits.py          # how long something waits before its next try, also when the clock was wrong
│   ├── mail_address.py   # what counts as one email address. The setup and the sending ask the same function
│   ├── news.py           # after the saving: tell the worker and the open pages
│   ├── queue.py          # jobs for the worker (Taskiq + Redis). A job is only a name
│   ├── loops.py          # what works in the background and goes on after an error
│   ├── auth/             # passkeys, password + TOTP, recovery codes, device approval; limits.py (every rule of the lockouts, no database), tries.py, traces.py
│   ├── risk/             # later (D39): GeoIP, Tor list, country and new-device checks
│   ├── audit.py          # read the log and check it; signed export (feature 17)
│   ├── alerts/           # letters.py (the texts), due.py (which emails may go out now), sending.py, mail.py, routes.py; later Web Push, Telegram, webhook
│   ├── vault/            # wrapped vault key, recovery
│   ├── files/            # folders, uploads, manifests, segment streaming
│   ├── accounts/         # Google and MEGA account management
│   ├── storage/          # base.py (StorageAdapter, Quota, Health), local_fake.py, gdrive.py, mega.py, s4.py, placement.py (plan_places), pieces.py (layout 1), moves.py
│   ├── bin/              # recycle bin, mass-delete guard
│   ├── shares/           # links, recipient routes, access log
│   ├── recent/           # encrypted history
│   ├── live.py           # live events over WebSocket (Redis pub/sub fan-out)
│   └── worker/           # __main__.py (its start), program.py (its parts), postman.py (the alerts), clock.py and plans.py (the timed jobs), alive.py (for Docker)
├── openapi.json          # the list of all routes; a test fails when it is old (D31)
└── tests/
    ├── try_it.py         # the owner tries a feature without a page (D31)
    ├── unit/
    ├── integration/      # real Postgres and Redis from Compose (enclave_test DB)
    └── fakes/            # in-memory and local-disk StorageAdapters with failure injection
```

## 10. Backend testing

- **Unit tests:** placement engine (every way with every mix of accounts, the guard, room and reservations, thousands of random account sets with any one account off), the piece layout (fixed examples, any chunk from any 2 of 3 pieces, a short last chunk), TOTP windows and reuse, lockout steps, hash chain, envelope encryption round-trip.
- **Integration tests:** full sign-in paths (passkey via `webauthn` test helpers, password + code, tripwire, device approval approve, deny, wrong and expired), upload → distribute → stream, moves (stopped at every step and started again), label changes, an account that stops answering and its repair, purge, shares (expiry, limit, lock after 5).
- **The test browser** plays the page, because the server can't encrypt: it signs in, makes keys, and encrypts names and chunks (D31). It lives only in `api/tests/`. Its fixed examples are saved as files and used again for the real page.
- **Fakes:** the local adapter can simulate outages, quota full, download limits and corrupt pieces. The gate tests switch an account off and prove files still open.
- **The main pool** has its own list of 20 tests to write first: `docs/2026-12-28-main-pool-design.md`, section 12.
- **Rule:** tests first for anything touching sign-in, crypto, placement or the audit log.

## 11. Backend hardening checklist

- [ ] Argon2id password hashes; the same generic error for a wrong email, password or code
- [ ] Every try to sign in counted in PostgreSQL before its calculation, by address and for the whole account (D39). Rate limits in Redis on the other public routes
- [ ] Session ids are 256-bit random and stored only as hashes; 30-minute idle and 12-hour absolute expiry; a new id after sign-in and step-up
- [ ] Google tokens, MEGA sessions, S4 keys, the TOTP secret and alert channel secrets encrypted at rest (AES-GCM envelope) under a master key read from a secret file
- [ ] Logs strip tokens, cookies, passwords, emails and names before writing
- [ ] Strict security headers from Caddy (CSP, HSTS, `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`)
- [ ] CORS allows only the app's own origin
- [ ] Requests capped at 64 KB, also without a stated size; uploads accepted only as chunks of 4 MiB plus overhead
- [ ] `uv.lock` with hashes; `pip-audit`; automated update PRs
- [ ] `ruff`, `mypy --strict`, `bandit` in CI; a failing check blocks the merge
- [ ] The DB role can't change tables; the audit table is INSERT-only; migrations use a separate role
- [ ] Containers non-root, read-only filesystem, all capabilities dropped, `no-new-privileges`
- [ ] Server clock kept in sync (TOTP and WebAuthn depend on it)
- [ ] Threat-model review and a test restore before real files go in
