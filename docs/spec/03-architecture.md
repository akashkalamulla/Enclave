# 03 · Architecture

## 1. System at a glance

```mermaid
flowchart TB
  subgraph Browser["Owner's browser (trusted, the only place keys and plaintext exist)"]
    UI["React SPA<br/>screens, TanStack Router, React Aria"]
    HOOKS["Feature hooks<br/>TanStack Query (server data), Zustand (UI state)"]
    CC["crypto/client.ts<br/>the only door to the worker"]
    CW["Crypto Web Worker<br/>holds every key; AES-GCM, Argon2id, HKDF"]
    APIC["Generated API client<br/>cookie + CSRF"]
    LIVE["Live events<br/>WebSocket client"]
    SW["Service Worker<br/>stream/download decryption, push, app-shell cache"]
    UI --> HOOKS
    HOOKS --> CC --> CW
    HOOKS --> APIC
    CW -- "lends one file key while playing" --> SW
    LIVE --> HOOKS
  end

  subgraph Server["Owner's server (sees ciphertext and metadata only)"]
    CADDY["Caddy<br/>HTTPS, security headers, static SPA, reverse proxy"]
    API["FastAPI api (Uvicorn)<br/>auth, vault, files, shares, security, audit, ws"]
    WORKER["Taskiq worker<br/>distribute, move, repair, integrity, purge, refresh, alerts"]
    PG[("PostgreSQL<br/>metadata, wrapped keys, lockouts, audit log")]
    REDIS[("Redis<br/>job queue, rate limits, pub/sub")]
    SPOOL[["Upload spool<br/>(capped disk, ciphertext only)"]]
    CADDY --> API
    API --> PG
    API --> REDIS
    API --> SPOOL
    WORKER --> PG
    WORKER --> REDIS
    WORKER --> SPOOL
  end

  subgraph Clouds["Storage providers (untrusted)"]
    G["Google Drive accounts<br/>G1, G2, G3 … (drive.file scope)"]
    M["MEGA accounts<br/>M1 … (session) or S4 (S3 API)"]
  end

  subgraph Out["Notification services"]
    PUSHS[Web Push services]
    SMTP[SMTP email]
    TG[Telegram bot API]
    WH[Webhooks: Discord, Slack]
  end

  PHONE["Owner's phone<br/>installed Enclave web app (trusted approver)"]

  APIC -- "HTTPS JSON, encrypted chunks" --> CADDY
  LIVE -- "WSS /api/v1/ws" --> CADDY
  SW -- "HTTPS Range requests for segments" --> CADDY
  WORKER -- "encrypted pieces" --> G
  WORKER -- "encrypted pieces" --> M
  API -- "read pieces to rebuild chunks" --> G
  API -- "read pieces to rebuild chunks" --> M
  WORKER --> PUSHS --> PHONE
  WORKER --> SMTP
  WORKER --> TG
  WORKER --> WH
  PHONE -- "approve / deny, passkey" --> CADDY
```

## 2. Components

| Component | Runs where | Responsibility | Never does |
| --- | --- | --- | --- |
| **React SPA** | Browser | All screens, routing, forms, state, calls the API | Holds keys; renders names as HTML |
| **Crypto Web Worker** | Browser (dedicated worker) | Argon2id, HKDF, AES-GCM, key wrapping, name and history encryption, chunk encryption and decryption | Talks to the network; persists anything |
| **Service Worker** | Browser | Answers `/stream/{fileId}` and download URLs by fetching and decrypting segments; receives Web Push; caches the app shell | Caches API responses or decrypted data |
| **Caddy** | Server (prod only) | TLS (automatic certificates), HSTS, CSP and other headers, serves the static SPA, proxies `/api` | — |
| **FastAPI api** | Server | Auth and sessions, vault key storage, folders and files metadata, upload intake, segment streaming (rebuilds from pieces), shares, security settings, audit, WebSocket events | Sees plaintext; stores credentials unencrypted |
| **Taskiq worker** | Server | Background jobs: distribute segments to clouds, moves and repairs, integrity check, bin purge, token refresh, quota sync, share expiry, audit signing, alert delivery, the joint entry of the log, deleting old rows. Its clock starts the timed jobs, and the database decides which one is due | Runs inside a request; gets the server key before it needs it |
| **PostgreSQL** | Server | All structured state and the audit log | Holds plaintext names or contents |
| **Redis** | Server | Taskiq broker, rate limits of routes that sign nobody in, device-approval channels, pub/sub for WebSocket fan-out. It has a password | Holds the only copy of something that matters: which alerts wait, when a timed job last ran and how often an address tried stands in PostgreSQL (D38, D39). AOF on |
| **Upload spool** | Server disk (capped) | Holds encrypted chunks until their pieces are uploaded and verified; 5 GB at most | Holds plaintext; is used by moves |
| **Storage adapters** | Inside api and worker | One interface over Google Drive, MEGA account and MEGA S4 | Leak which provider to the rest of the code |
| **Phone app (PWA)** | Owner's phone | Approves new devices, receives alerts, lock and sign out everywhere, browse and play | — |

## 3. Main flows

### 3.1 Sign-in: password + code, new device, unlock

```mermaid
sequenceDiagram
  autonumber
  participant B as New browser
  participant A as FastAPI
  participant R as Redis
  participant D as PostgreSQL
  participant W as Worker
  participant P as Owner's phone
  B->>A: POST /auth/password {email, password, code}
  A->>D: count this try. Is the address locked? Then 423 with the time that is left
  A->>A: Argon2id hash + code of the app, without a connection to the database
  A->>D: decide. Wrong: leave its trace, 401 with the tries that are left. Right: tries and locks are 0 again
  A->>D: audit_event "password+code ok" (same tx)
  A-->>B: 202 {next: "device_approval"}
  B->>A: POST /auth/device/request
  A->>D: device_approval {number: 47, expires: +2 min}
  A->>W: enqueue push (high priority)
  A-->>B: {number: 47, expires_at}
  B->>A: WS subscribe approval:{id}
  W->>P: Web Push "New sign-in: Chrome on Windows, Colombo"
  P->>A: GET approval details (trusted session)
  P->>P: shows 18 · 47 · 92
  P->>A: POST /devices/{id}/approve {number: 47} + passkey assertion
  A->>D: approval = approved, device trusted 30 days, audit_event
  A->>R: publish approval:{id} approved
  A-->>B: WS "approved" + Set-Cookie session (HttpOnly, Secure, SameSite=Strict)
  B->>A: GET /vault
  A-->>B: wrapped vault key + Argon2id salt and params
  B->>B: Crypto worker: Argon2id(passphrase) → KEK → unwrap vault key → HKDF working keys
```

If the number is wrong or the owner taps Deny, the server kills the pending session, bans the IP, revokes all sessions, broadcasts `lock_everywhere`, writes the audit event and sends a high-priority alert.

### 3.2 Upload a file

```mermaid
sequenceDiagram
  autonumber
  participant UI as React UI
  participant CW as Crypto worker
  participant A as FastAPI
  participant S as Spool
  participant Q as Redis (Taskiq)
  participant W as Worker
  participant G as Google / MEGA accounts
  UI->>A: POST /storage/preview {sizes, folder, choice}
  A-->>UI: the place on each account, space, safety, what is missing
  UI->>CW: newFile(name)
  CW-->>UI: fileId, wrapped file key, encrypted name
  UI->>A: POST /uploads {folder, enc_name, wrapped_key, size, segments, choice}
  A->>A: plan_places for the whole file, then reserve the room
  A-->>UI: upload id, chunk size (409 no_place up front if there is no place)
  loop each 4 MiB chunk (a few in flight, backpressure)
    UI->>UI: file.slice(n)
    UI->>CW: encryptChunk(bytes, n, isLast) (transferable)
    CW-->>UI: chunk ciphertext + SHA-256
    UI->>A: PUT /uploads/{id}/chunks/{n} (with SHA-256)
    A->>A: verify hash
    A->>S: append to segment
    alt segment complete
      A->>Q: distribute_segment(segment)
    end
  end
  UI->>A: POST /uploads/{id}/complete
  W->>S: read the segment chunk by chunk
  W->>W: cut each chunk into 2 halves, zfec adds a third part (a full copy stays whole)
  par each piece or copy in parallel
    W->>G: put(random name, piece)
  end
  W->>G: verify
  W->>A: piece rows saved, spool wiped
  A-->>UI: WS "segment stored on G3, G4, M1"
```

The place is planned once for the whole file, so every segment uses the same accounts and the window shows what really happens. How a place is chosen: `04-backend.md` §4.

### 3.3 Stream a video (with seeking)

```mermaid
sequenceDiagram
  autonumber
  participant V as video element
  participant SW as Service worker
  participant CW as Crypto worker
  participant A as FastAPI
  participant C as Cloud accounts
  V->>SW: GET /stream/{fileId} Range: bytes=1288490188-
  SW->>CW: (once per playback) lend file key
  SW->>SW: map plaintext range → chunk indexes → segment n + offsets
  SW->>A: GET /api/v1/files/{id}/segments/{n} Range: bytes=x-y
  A->>C: read the small range of these chunks from 2 pieces (Google first, MEGA only when needed)
  A->>A: put the chunks together with zfec → stream the ciphertext
  A-->>SW: 206 ciphertext bytes
  SW->>SW: AES-GCM decrypt each chunk (AAD = fileId, index, isLast)
  SW-->>V: 206 Partial Content (plaintext slice)
  Note over SW: on decrypt failure → stop with "file damaged"<br/>on close or lock → drop lent key
```

### 3.4 Share a file and open it as a recipient

```mermaid
sequenceDiagram
  autonumber
  participant O as Owner UI
  participant CW as Crypto worker
  participant A as FastAPI
  participant R as Recipient browser
  O->>A: POST /auth/step-up (passkey)
  O->>CW: makeShare(fileId, password?)
  CW-->>O: share key (stays local), file key + name wrapped for the share, password verifier input
  O->>A: POST /shares {file, wrapped_key, enc_name, expiry, max_downloads, view_only, verifier}
  A-->>O: token
  O->>O: link = /s/{token} with the share key in the URL fragment
  Note over O,R: owner sends link and password through different apps
  R->>A: GET /s/{token} (the fragment is never sent)
  A-->>R: link meta (expiry, downloads left, needs password)
  R->>A: POST /s/{token}/unlock {password proof}
  A->>A: check verifier (5 wrong → lock), audit + alert
  A-->>R: wrapped file key + encrypted name + manifest
  R->>R: unwrap with share key (+ password) → decrypt in browser
  R->>A: GET /s/{token}/segments/{n} (enforce expiry, limit, view-only)
  A-->>R: ciphertext → decrypted locally
```

### 3.5 Move files: a folder's rule, a file's choice or an account changes

```mermaid
sequenceDiagram
  autonumber
  participant UI as FolderView
  participant A as FastAPI
  participant W as Worker
  participant C as Clouds
  UI->>A: PUT /folders/{id}/rule {way: "one_account", account_id: G1, backup: true} (step-up)
  A->>A: plan_places for every file it touches (nothing is written yet)
  alt one file has no place
    A-->>UI: 409 no_room, with the GB that are missing
  else every file has a place
    A->>A: save the rule, a move_job and one move_task for each file, audit event (same tx)
    A-->>UI: id of the move job
  end
  loop each file
    W->>C: read the old parts, write the new parts in small blocks
    W->>C: check each new part (SHA-256)
    W->>A: switch: the file now uses the new parts (one DB step)
    W->>C: erase the old parts (only after the switch)
  end
  A-->>UI: WS progress "Moving 3 files · 40%"
```

The same steps run for a file's own choice, a move to a folder with another rule, "How normal files are kept", a new label, removing an account, and a repair.

- **All or nothing at the start.** If one file has no place, the whole change is refused. Only a repair may start with a part of the files.
- **The new choice counts at once** for new files. The old files follow in the background, with a banner and **Pause**. There is no Cancel: the owner picks again, and the newest choice wins.
- **Files open the whole time,** from the old parts until the switch.
- **After a restart** a move goes on by itself at the part where it stopped.

All rules: `docs/2026-12-28-main-pool-design.md`, sections 6 and 7.

### 3.6 Delete, recycle bin and purge (crypto-shredding)

```mermaid
flowchart LR
  D[Delete file] --> BIN["deleted_at set<br/>appears in Recycle bin"]
  BIN -->|Restore| BACK[Back in its folder]
  BIN -->|"retention ends (30 days default)<br/>or Delete forever (step-up)"| SHRED["Step 1: destroy wrapped file key"]
  SHRED --> ERASE["Step 2: delete pieces from every account"]
  ERASE --> TRASH["Step 3: empty provider trash (if setting on)"]
  TRASH --> LOG[audit event + summary card]
  D -.->|"50+ deletes in 10 min"| GUARD["Mass-delete guard:<br/>pause, require passkey, alert"]
```

### 3.7 Add a Google Drive account

```mermaid
sequenceDiagram
  autonumber
  participant UI as AddAccount screen
  participant A as FastAPI
  participant GO as Google OAuth
  participant GD as Google Drive API
  Note over UI,A: one-time: owner saves own OAuth client ID and secret<br/>(secret envelope-encrypted, never shown again)
  UI->>A: POST /auth/step-up (passkey)
  UI->>A: POST /accounts/google/start {role: pool or primary}
  A-->>UI: Google auth URL (scope drive.file, offline access, state + PKCE)
  UI->>GO: popup: owner picks account and consents
  GO->>A: GET /accounts/google/callback?code&state
  A->>GO: exchange code → refresh token
  A->>GD: read the space (free 15 GB or paid)
  A->>GD: test upload and delete a 1 KB encrypted piece
  A->>A: envelope-encrypt refresh token with the server key, save storage_account G3 with its label
  A-->>UI: checks passed, account added (audit + alert)
```

MEGA is similar: email, password and 2FA code are posted once. The adapter logs in, keeps only the session (envelope-encrypted) and discards the password. It then reads the plan, tests upload and delete, and saves the account with its label. S4 uses an access key, secret, endpoint and bucket instead.

A new account starts empty. Nothing moves to it by itself.

### 3.8 An account closes, and the owner starts the repair

```mermaid
sequenceDiagram
  autonumber
  participant O as Owner
  participant A as FastAPI
  participant W as Worker
  participant C as Clouds
  W->>C: hourly check (every failed request counts too)
  C--xW: no answer, 3 times in about 20 minutes
  W->>A: status not_answering, audit event (same tx), alert, then a reminder every day
  Note over A,C: files still open from the other parts, and nothing is moved
  O->>A: Test connection or Reconnect: solved, the story ends here
  O->>A: or "This account is gone": POST /accounts/{id}/preview
  A-->>O: what is missing, what fits where, which files are lost
  O->>A: POST /accounts/{id}/gone {use, new home} (step-up), "Start the repair"
  loop each file with a missing part
    W->>C: read the other parts, work out the missing one, write and check it on a new account
    W->>A: switch (one DB step)
  end
  W->>A: repair finished, saved sign-in erased (audit event)
```

Enclave can't tell a closed account from one that only needs a new sign-in. So it tells the owner, and **the owner decides** (D28). The repair works while the vault is locked, because it only touches encrypted parts. All rules: the design, section 8.

## 4. Deployment topology

```mermaid
flowchart LR
  NET((Internet)) -->|80/443| CADDY
  subgraph host["VPS or home server · Docker Compose (prod)"]
    CADDY[caddy] -->|internal net| API[api]
    API --> PG[(postgres<br/>encrypted disk)]
    API --> RD[(redis<br/>AOF)]
    WK[worker] --> PG
    WK --> RD
  end
  WK -->|HTTPS| CLOUDS[Google / MEGA]
  API -->|HTTPS| CLOUDS
  BK["nightly pg_dump → age-encrypted → off-site"] -.-> PG
```

Only Caddy is exposed. The api, worker, postgres and redis services sit on an internal Docker network. Development adds `web` (the Vite dev server) and `mailpit`, and has no Caddy; see `08-dev-environment.md`.

## 5. Cross-cutting conventions

- **Base path** `/api/v1`. JSON everywhere except chunk uploads (binary body) and segment streaming (binary, `Range`).
- **Auth** by cookie session + CSRF header (`X-CSRF-Token`, proposed name). Public routes are explicitly marked.
- **Errors:**
  - `401` → not signed in. After a wrong try it is `{"code": "wrong_sign_in"}` with `tries_left` and `lock_seconds` (D39).
  - `403` with `{"code": "step_up_required"}` → passkey step-up, then retry once.
  - `403` generic → blocked for another reason: a ban (feature 7), later the country or Tor.
  - `423` with `{"code": "locked"}` → this address is locked, with the time left in `lock_seconds` and `Retry-After` (D39).
  - `429` → too many of something else, like test alerts.
  - `413` with `{"code": "too_large"}` → the request is longer than 64 KB (D39).
  - `503` with `{"code": "busy"}` → try again after `Retry-After`. This never costs a try.
  - `409` → conflict (e.g. a folder move into itself). For storage, `{"code": "no_place"}`, `"no_room"` or `"pool_too_small"`, with the numbers for the window: the GB or the accounts that are missing.
  - `422` → validation failure.
- **Live events** go over one WebSocket per signed-in browser, fanned out through Redis pub/sub. It only sends, and it holds no names: an id or a number, and the page asks the API for the rest. It is no click, so it keeps no session alive (D38):
  - `device.approval_requested`
  - `upload.progress`
  - `segment.stored`
  - `alert.new` (the kind and the number of the entry)
  - `files.changed`
  - `move.progress` (with the id of the move job)
  - `account.changed`
  - `vault.lock_everywhere`
  - `session.revoked`
- **Idempotency.** Chunk uploads are idempotent by `(upload_id, n, sha256)`. Moves and purges are idempotent and safe to retry.
- **Time.** UTC in the DB and API. The UI shows local time (Asia/Colombo for the owner).
