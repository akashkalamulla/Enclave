# 05 · Frontend (React single-page app)

**Decision:** a **React 19.3 single-page app built with Vite 8**, served as static files by Caddy. It lives in `web/` next to `api/` in one monorepo. Why not Next.js or SvelteKit: zero-knowledge means the server can't render a single useful page, because names and contents exist only after the browser decrypts them. Server rendering buys nothing, adds a Node server to run and attack, and its inline hydration scripts fight a strict CSP. See `10-decisions.md` (D5).

## 1. Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | TypeScript, `strict` | API mismatches fail at build time |
| Build and dev server | **Vite 8** (Rolldown bundler, stable since March 2026) | Instant reload in Docker; fast builds |
| UI | **React 19.3** (Sept 2026) | Passes Trusted Types objects through to DOM sinks without turning them into strings; largest ecosystem |
| Routing | **TanStack Router**, file-based | Type-checked paths, params and search params in a pure SPA |
| Server data | **TanStack Query v5** | Caching, retries, refetch on live events |
| API client | **@hey-api/openapi-ts** + its TanStack Query plugin | Generated from FastAPI's OpenAPI schema; never hand-written |
| UI state | **Zustand** | Upload queue, selection, lock status (never keys) |
| Forms | **React Hook Form** + **Zod** | Field rules mirror the Pydantic models |
| Components | **React Aria Components** | Accessible primitives (keyboard, focus, screen readers), styled by us |
| Styling | **Tailwind CSS v4** with design tokens as CSS variables (`@theme`) | Compile-time CSS; no runtime style injection to allow in the CSP |
| Passkeys | **@simplewebauthn/browser** | WebAuthn browser calls; pairs with `py_webauthn` |
| Encryption | **WebCrypto** (AES-256-GCM, AES-KW, HKDF, SHA-256) | Built in, hardware-accelerated, non-extractable keys |
| Key derivation | **hash-wasm** (Argon2id in WebAssembly) | WebCrypto has no Argon2; hash-wasm is maintained, while argon2-browser hasn't released since 2022 |
| Worker calls | **Comlink** | Call worker functions as async functions |
| Service worker and PWA | **vite-plugin-pwa** in `injectManifest` mode | Hand-written service worker; the plugin adds the manifest and app-shell caching |
| Long lists | **TanStack Virtual** | Thousands of items scroll smoothly |
| Icons | **Lucide** at 18 px, stroke 1.8 | Matches the design |
| QR codes | A small QR library (e.g. `qrcode`) | Renders the authenticator setup QR in the browser |
| Tests | **Vitest**, **Testing Library**, **MSW**, **Playwright**, **axe** | See §11 |

Keep the dependency list short. Every library is code that runs next to decrypted files.

## 2. Architecture

```mermaid
flowchart TB
  subgraph Tab["Browser tab"]
    R["Screens and routes<br/>TanStack Router · React Aria · design tokens"]
    H["Feature hooks<br/>TanStack Query (server data) · Zustand (UI state)"]
    CC["crypto/client.ts<br/>the only door to the worker"]
    L["Live events<br/>WebSocket: alerts, approvals, progress"]
    AC["Generated API client<br/>cookie session + CSRF"]
    R --> H
    H --> CC
    H --> AC
    L --> H
  end
  CW["Crypto Web Worker<br/>holds every key (non-extractable)<br/>AES-GCM · Argon2id · HKDF · AES-KW"]
  SW["Service Worker<br/>decrypts streams and downloads with a lent file key<br/>push · app-shell cache"]
  CC --> CW
  CW -- lends one file key while it plays --> SW
  AC -->|"only ciphertext, wrapped keys, ids"| API[("FastAPI /api/v1")]
  SW -->|Range requests for segments| API
  L --> API
```

Screens call feature hooks. Hooks talk to two things: the generated API client for server data, and `crypto/client.ts` for anything involving a key. **Only the crypto worker holds keys.** It lends one file key to the service worker while that file plays.

## 3. Encryption in the browser

All encryption runs in one dedicated Web Worker, and the React page never holds a key. The page sends work ("encrypt this chunk", "decrypt these names") and gets back only results. The key hierarchy and formats are defined in `02-security-model.md` §4–5; the frontend implements exactly that.

- **Unlock.**
  1. `GET /vault` returns the wrapped vault key with its Argon2id salt and parameters.
  2. The worker derives the KEK with hash-wasm and decrypts the vault key bytes.
  3. It imports them as a non-extractable HKDF key, derives the file-wrapping, name and history keys, and zeroes the raw bytes.
  - Argon2id (256 MiB, 3 passes) is slow on purpose, so the unlock screen shows progress. Time it on the owner's phone during feature 9.
- **Chunks.** AES-256-GCM per 4 MiB chunk with a fresh random 96-bit nonce. AAD = file id ‖ chunk index ‖ is-last flag.
- **Names and history.** Encrypted with the name and history keys. Lists are decrypted in one batch when they arrive.
- **Randomness.** Only `crypto.getRandomValues` and WebCrypto key generation. There is no crypto code beyond WebCrypto and hash-wasm, and no home-made primitives.
- **Nothing key-shaped is stored.** No keys, passphrases or plaintext in `localStorage`, `sessionStorage`, IndexedDB or any cache. A refresh means unlocking again.
- **Locking** terminates the crypto worker (every key gone at once), tells the service worker to drop lent keys, clears decrypted names from the TanStack Query cache and shows `/unlock`. Triggers:
  - The idle timeout
  - The Lock button
  - Sign-out
  - The server's `vault.lock_everywhere` event (tripwire, phone deny, "Lock vault everywhere")
  - A lock in another tab (via `BroadcastChannel`)

**Worker API (proposed, via Comlink):**

```ts
interface CryptoWorker {
  setupVault(passphrase: string): Promise<{ wrappedByKek: Uint8Array; wrappedByRecovery: Uint8Array; argon2: Argon2Params; recoveryKey: string; fingerprint: string }>;
  unlock(passphrase: string, wrapped: Uint8Array, argon2: Argon2Params, onProgress?: (p: number) => void): Promise<{ fingerprint: string }>;
  unlockWithRecoveryKey(recoveryKey: string, wrapped: Uint8Array): Promise<void>;
  newFile(name: string): Promise<{ fileId: string; wrappedFileKey: Uint8Array; encName: string }>;
  encryptChunk(fileId: string, index: number, isLast: boolean, plain: ArrayBuffer): Promise<{ cipher: ArrayBuffer; sha256: string }>;
  decryptChunk(fileId: string, wrappedFileKey: Uint8Array, index: number, isLast: boolean, cipher: ArrayBuffer): Promise<ArrayBuffer>;
  encryptName(name: string): Promise<string>;
  decryptNames(encNames: string[]): Promise<string[]>;
  encryptHistory(entry: RecentEntry): Promise<string>;
  decryptHistory(blobs: string[]): Promise<RecentEntry[]>;
  makeShare(wrappedFileKey: Uint8Array, encName: string, password?: string): Promise<{ shareKey: string; wrappedForShare: Uint8Array; nameForShare: string; verifierInput?: Uint8Array }>;
  lendFileKey(fileId: string, wrappedFileKey: Uint8Array, port: MessagePort): Promise<void>;
  rotateVaultKey(/* … */): Promise<void>;
  lock(): void;
}
```

## 4. State and data flow

| State | Examples | Home | Survives a refresh? |
| --- | --- | --- | --- |
| Server data | Encrypted folder lists, accounts, quotas, shares, audit events | TanStack Query cache | No; refetched |
| Decrypted view data | File and folder names, Recent entries, search index | TanStack Query cache / in-memory, filled through the worker | No; cleared on lock |
| Keys | Vault key, working keys, file keys | Crypto worker only | No |
| UI state | Upload queue, selection, open dialogs, lock status | Zustand | No |
| URL state | Current folder, sort, search text, open dialog | TanStack Router search params | Yes |
| Unfinished uploads | Upload ids and chunks received | Server (`GET /uploads`, `GET /uploads/{id}`) | Yes |

**Opening a folder:**

1. `/folders/$folderId` prefetches `GET /folders/{id}/children`.
2. A `select` step sends the encrypted names to the worker in one batch.
3. The list is sorted in the browser and drawn with TanStack Virtual.
4. A rename encrypts in the worker, sends `PATCH`, updates the list at once, and rolls back on error.

**Search "runs on this device".** After unlock, `GET /folders/tree` and paged file lists are decrypted in the worker into an **in-memory index** (names, folder paths, types). Ctrl K searches it. The index is dropped on lock **(proposed)**.

**Live events.** One WebSocket (`/api/v1/ws`) after sign-in. The page opens the line first and then loads what is on the screen, also after a reconnect. In the other order it would miss what happens in between. **What the page loads by itself is no click:** it sends the header `X-No-Click: 1` with every request that nobody clicked for, like a refetch after a live event. Otherwise a session would never end while somebody tries passwords (D38). The line only sends: a page that writes into it is cut off.

| Event | App reaction |
| --- | --- |
| `device.approval_requested` | Number-matching dialog on trusted devices |
| `upload.progress`, `segment.stored` | Update the transfers panel |
| `move.progress` | Update the "Moving files" banner and the repair window |
| `account.changed` | Refetch the accounts; update the Main pool page and the meter in the side menu |
| `alert.new` | Toast; refetch Activity and the number at the bell and in the side menu |
| `files.changed` | Refetch that folder |
| `vault.lock_everywhere` | Lock immediately |
| `session.revoked` | Lock and sign out. Then the server closes the line, with the number 4401 |

| The line closes with | App reaction |
| --- | --- |
| 4401 | The session has ended. Sign out, and don't connect again |
| 1011 | A bug in the server. The reason is its code, like `E-7Q4K`. Connect again |
| 1013 | The database does not answer right now. Connect again |
| Another number, or none | Connect again |

**Connecting again:** after 1, 2, 4 and then more seconds, at most 60, each time a little more or less, so that all tabs don't come at the same moment. The browser does not tell a page why a line did not open. So the page also loads the number at the bell after each try, with `X-No-Click: 1`: a `401` there says that the session has ended.

**Errors handled the same way everywhere:**

- `401` → `/sign-in`, keeping the page. On the sign-in page itself, `401 wrong_sign_in` says how many tries are left (`tries_left`) and how long the next lock lasts (`lock_seconds`). Before the first try, the page asks `GET /auth/tries` (D39).
- `403 step_up_required` → passkey dialog, then retry once.
- `403 setup_not_finished` → back to `/setup`. `403 new_password_needed` → the window "New password needed" (D36).
- `503 busy` → try again after the seconds in `Retry-After`.
- `423` and `429` → a wait message with the time left, never which check failed. For `423` the time is in `lock_seconds`, and after a reload in `GET /auth/tries`.
- `413 too_large` → the request was longer than 64 KB (D39). That is a mistake of the page, not of the owner.
- `409` → inline conflict message. For storage (`no_place`, `no_room`, `pool_too_small`) the window says what is missing and offers a way out, for example "Add a free account".

## 5. Routes and screens

Every board on the approved canvas becomes a route, a dialog, or a state of one of them. Dialogs live in the URL (`?dialog=share`), so Back closes them. Full screen specs are in `06-ui-screens.md`. Route names marked **(proposed)** are new and may change.

| Route | Boards | Guard | Feature |
| --- | --- | --- | --- |
| `/setup` | `Setup`, `SetupPasskey`, `SetupAuthenticator`, `SetupCodes`, `SetupPassphrase`, `SetupKit`, `SetupFinish` | Public, until the first code from the app is confirmed (D36). `GET /setup` says it | 3, 6, 7, 8, 9 |
| `/sign-in` | `SignIn` steps 1–2, with the states `SignInWrong`, `SignInLocked`, `SignInCode` | Public | 3, 6, 7, 8 |
| `/unlock` | `SignIn` step 3 on a new sign-in; `Unlock` when the vault locked itself, with `UnlockBusy`, `UnlockWrong`, `UnlockKit`, `UnlockFresh`; `PhoneUnlock` | Session | 9 |
| `/` | `Files`; `FirstRun` while no account is connected; `FirstFiles` while there are no files; `PhoneFiles` | Session + unlocked | 10, 11, 12 |
| `/folders/$folderId` | `FolderView` | Session + unlocked (+ folder passkey) | 10, 13 |
| `?dialog=new-folder` | `NewFolder` | As its page | 10, 13 |
| `?dialog=search` **(proposed)** | `Search` (Ctrl K and Filters) | Session + unlocked | 10 |
| `?dialog=add-files` **(proposed)** | `Main` with `AddLeaveOut` and `AddChoose`; `PhoneAddFiles` | As its page | 12, 13 |
| `?dialog=place&file=…` **(proposed)** | `ChangePlace` | As its page; step-up to save | 13 |
| `?dialog=uploads` **(proposed)** | `UploadPanel` | As its page | 12, 13 |
| `/files/$fileId` **(proposed)** | `Preview`, `PreviewPdf`, `PreviewPhoto`, `PreviewNone`, `PreviewDamaged`; `PhonePlay` | Session + unlocked (+ folder passkey) | 14 |
| `/recent` | `Recent`, `PhoneRecent` | Session + unlocked | 15 |
| `/starred` | `Starred` | Session + unlocked | 15 |
| `/bin` | `RecycleBin` | Session + unlocked | 15 |
| `/shared` | `SharedLinks`, `PhoneShared` | Session + unlocked | 16 |
| `?dialog=share&file=…` | `Share` | Step-up to create | 16 |
| `/storage` | `MainPool`, `PhoneMainPool`; the small windows on `AccountWindows` and `AccountChanges` | Session; step-up per change | 11, 13, 17 |
| `/storage/add/google` | `AddAccount` | Step-up | 11 |
| `/storage/add/mega` | `AddMega` | Step-up | 11 |
| `/security` | `Security`; the small windows on `SecurityWindows`; `Authenticator`, `AuthenticatorCodes`, `AuthenticatorReset`, `AuthenticatorRemove` | Session; step-up per change | 3, 5, 6, 7, 9, 17 |
| `/activity` | `Activity`, `PhoneActivity` | Session | 4, 5, 17 |
| `/more` **(proposed)** | `PhoneMore` | Session | 8 |
| `/phone-setup` **(proposed)** | `PhoneSetup` | Session, in the installed phone app | 8 |
| `/approve/$requestId` | `PhoneApproval` | Trusted-device session | 8 |
| `/s/$token` | `Recipient` and its states: `RecipientEmail`, `RecipientOpen`, `RecipientView`, `RecipientLocked`, `RecipientExpired`, `RecipientRevoked` | Public | 16 |
| `/stream/$fileId` | Not a page: handled by the service worker | — | 14 |

- **Guards** are TanStack Router `beforeLoad` checks: `requireSession`, `requireUnlocked`, `requireFolderPasskey`. They redirect to `/sign-in` or `/unlock` and come back afterwards. The server enforces the real rules; guards only save pointless requests.
- **Sign-in is one screen with steps,** driven by a `useReducer` state machine. The server's answer decides the next step (code needed, waiting for approval, done).
- Each route is code-split. The crypto worker loads once, at unlock.
- **The small windows** (`FileWindows`, `AccountWindows`, `AccountChanges`, `SecurityWindows`), the passkey window (`StepUp`) and the messages (`Messages`) are dialogs and toasts of the page they come from. They have no URL of their own **(proposed)**, so a reload closes them.

## 6. Uploads, downloads and streaming

**Upload pipeline:**

1. **Pick:** button, drag and drop, or a folder. The **Add files** window opens with the rule of this folder. `POST /storage/preview` gets only the sizes and the choice, and says where the files will go, how much space they take and how safe they are. After **Encrypt & upload**, each file joins the Zustand queue.
2. **Register:** the worker makes the file key and encrypted name, then `POST /uploads` sends them, with the choice if the owner picked another one than the folder's.
3. **Read and encrypt:** `file.slice()` reads one 4 MiB chunk at a time. Bytes go to the worker as transferables (no copy), and the worker returns the ciphertext and its SHA-256.
4. **Send:** `PUT /uploads/{id}/chunks/{n}`, a few in flight, each retried with back-off. The reader never runs more than a few chunks ahead (backpressure), so memory stays flat.
5. **Finish:** `POST /uploads/{id}/complete`. Progress ("Uploading encrypted pieces to Drive · Pool B and MEGA · Free", "Saved on 3 accounts") arrives over the WebSocket.

- Pause, resume and cancel per file.
- A file that has no place (any more) waits in the uploads panel under **Needs your choice**. It never goes to another account by itself.
- **After a refresh or crash:** list unfinished uploads from the server and ask the owner to pick the same file again. Check its size and first-chunk hash, unwrap the stored file key and send only the missing chunks.
- Leaving the page during uploads asks for confirmation first.

**Streaming playback.** A `<video>` points at `/stream/{fileId}`, which the service worker answers:

1. It receives a byte range.
2. It maps the range to chunk indexes and segment offsets (fixed chunk sizes).
3. It fetches `/api/v1/files/{id}/segments/{n}` with `Range`.
4. It decrypts each chunk with the lent file key, trims to the range and returns `206 Partial Content`.

A decrypt failure stops playback with "file damaged". The key is dropped when the player closes or the vault locks.

**Downloads** go through the service worker as a decrypting stream, so the browser saves files of any size. **Images and PDFs** decrypt to in-memory `blob:` URLs that are revoked on close or lock. **Thumbnails** are not in v1; later they could be made in the browser and stored encrypted.

## 7. Design system

The glass style from the canvas becomes design tokens in `web/src/styles/tokens.css`, read by Tailwind through `@theme`.

| Token | Value | Used for |
| --- | --- | --- |
| Page background | `#070b16` with three soft radial glows: teal `rgba(45,212,191,.30)` top-left, indigo `rgba(99,102,241,.34)` right, sky `rgba(56,189,248,.18)` bottom | Behind everything |
| Glass surface | `rgba(17,23,40,.55)`, 1 px border `rgba(255,255,255,.1)`, `backdrop-filter: blur(25px) saturate(140%)`, shadow `0 12px 40px rgba(0,0,0,.28)` + inset `0 1px 0 rgba(255,255,255,.06)` | Sidebar, header, panels, dialogs |
| Text | `#e8edf6` main, `#a9b4c8` secondary, `#8a95ab` muted, `#c3cbdb` nav | All text |
| Accent | Teal `#5eead4`; links `#7dd3c8` (hover `#b6f5ec`) | Primary actions, focus ring, safe states |
| Supporting hues | Violet `#c4b5fd`, blue `#93c5fd`, indigo `#c7d2fe` | Provider and folder chips |
| Warning and danger | Orange `#fdba74`; rose `#fda4af`, `#fb7185` | Expiring items, alerts, delete forever |
| Chip tints | e.g. blue `rgba(96,165,250,.14)`, teal `rgba(94,234,212,.12)`, violet `rgba(167,139,250,.16)`, orange `rgba(251,146,60,.14)`, rose `rgba(251,113,133,.14)` | Badge backgrounds |
| Corners | 8 px chips, 10–12 px controls, 16–20 px cards, 24 px panels | Shapes |
| Type | **Inter** 14/1.5 body, **Space Grotesk** headings, **JetBrains Mono** for codes, hashes and keys | Text styles |
| Sizes | 44 px minimum control height; 18 px icons, stroke 1.8, round caps and joins | Touch targets, icons |
| Focus | `outline: 2px solid #5eead4; outline-offset: 2px` | Keyboard focus |

**Components** (in `web/src/ui/`, built on React Aria): Button, IconButton, TextField, PasswordField, CodeField (6-digit, `autocomplete="one-time-code"`), Switch, Select, RadioGroup, Dialog, Menu, Tabs, Toast, Tooltip, Breadcrumbs, FileList (keyboard grid), DropZone, ProgressBar, Meter (storage), ProviderChip (G1/M1, star = primary account, dashed = free), PlacePicker (the three ways; used in Add files, Change where a file lives, Folder view, New folder and on the phone), StatusBadge, NumberMatch, ScoreRing.

**Rules:**

- **Blur only on big surfaces** (sidebar, header, dialogs), never per row. Where `backdrop-filter` is unsupported, or with a "Reduce glass" setting, surfaces fall back to solid `rgba(17,23,40,.92)`.
- **Never colour alone:** chips carry codes, and warnings carry words.
- **Accessibility:** visible focus, 44 px targets, labels on icon buttons, live regions for upload progress and alerts, `prefers-reduced-motion` respected, and contrast checked **on glass** (the glows lighten some areas). Text needs 4.5:1.
- **Self-hosted fonts and icons,** with no CDNs.
- **Dark first.** Only dark is designed, and the approved canvas has no light-theme toggle; tokens leave room for light later.

## 8. Phone app (PWA)

- It is the same web app, installed to the Home Screen, with a phone layout (the sidebar becomes a bottom tab bar). It **approves new devices** (`PhoneApproval`, 390 × 844), **receives push alerts**, offers **lock everywhere** and **sign out everywhere**, and can browse and play files.
- **Becoming trusted:**
  1. Add it to the Home Screen.
  2. Sign in with a passkey stored on the phone.
  3. Approve the phone from an already-trusted computer (at first setup, the first device is trusted).
  4. Tap **Turn on alerts**, which saves the push subscription on the device record.
- **iPhone and iPad:** Web Push works only for web apps added to the Home Screen (iOS/iPadOS 16.4+), and the permission prompt must follow a tap. **Android:** push works in Chrome, but installing is recommended.
- **Push payloads carry no file names,** only the event type and id.
- **Offline:** the app shell is cached so the approval screen opens fast. Files are never cached (but see the Starred offline option in `11-open-questions.md`).
- **Approval end to end:**
  1. A push arrives: "New sign-in: Chrome on Windows, Colombo".
  2. Tapping it opens `/approve/$id`, which shows 3 numbers.
  3. The owner taps the one shown on the new browser, then confirms with the phone's passkey.
  4. Deny or a wrong number triggers the backend lockdown. The request expires in 2 minutes.

## 9. Frontend security checklist

- [ ] Strict CSP in production: `default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'` (`'wasm-unsafe-eval'` only for Argon2id WebAssembly)
- [ ] Trusted Types enforced (supported in all major browsers since February 2026; React 19.3 supports it)
- [ ] No `dangerouslySetInnerHTML`, `eval` or `new Function` (lint rule)
- [ ] No third-party scripts, analytics, error trackers, fonts or CDNs
- [ ] `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Referrer-Policy: no-referrer`
- [ ] `Permissions-Policy`: camera, microphone, geolocation and payment off; `publickey-credentials-get` only for self
- [ ] Share-link keys are read from `location.hash`, then removed with `history.replaceState`
- [ ] Previews never run code: SVG only via `<img>`, HTML as plain text, type decided after decryption
- [ ] File and folder names always rendered as text
- [ ] The service worker never caches API responses or decrypted data; its scope is never widened
- [ ] `autocomplete="one-time-code"` on code fields, `autocomplete="webauthn"` for passkey autofill
- [ ] Exact dependency versions, a lockfile with integrity hashes, `npm ci` in Docker, `npm audit`, reviewed new dependencies
- [ ] No public source maps in production
- [ ] Idle lock, lock-on-signal and cross-tab lock covered by end-to-end tests

The dev server needs a looser CSP for hot reload, so the strict CSP comes from Caddy in production, and a Playwright run against the production build catches CSP breakage.

## 10. Project structure (`web/`)

```text
web/
├── Dockerfile                # dev: Vite server; prod: build stage → static files copied into the Caddy image
├── package.json              # exact versions; package-lock.json committed
├── vite.config.ts            # React, TanStack Router plugin, PWA plugin, /api + WS proxy
├── openapi-ts.config.ts      # generates src/api from api/openapi.json
├── playwright.config.ts
├── CLAUDE.md                 # frontend rules for AI agents (see 09-agent-instructions.md)
├── public/                   # manifest icons, self-hosted fonts
├── e2e/                      # Playwright tests, one file per feature
└── src/
    ├── main.tsx              # router, query client, providers
    ├── routes/               # file-based routes, e.g. folders.$folderId.tsx
    ├── features/             # one folder per feature: components, hooks, tests
    │   ├── auth/             # sign-in steps, passkeys, authenticator setup, recovery codes
    │   ├── setup/            # first-time setup
    │   ├── vault/            # unlock, recovery kit, lock
    │   ├── folders/          # lists, breadcrumbs, new folder, rules, search index
    │   ├── uploads/          # queue, pipeline, resume, transfers panel
    │   ├── player/           # previews and video player
    │   ├── storage/          # accounts, add Google, add MEGA, placement, integrity
    │   ├── shares/           # share dialog, shared links, recipient page
    │   ├── bin/  recent/  starred/
    │   ├── security/         # settings, sessions, devices, bans, API keys
    │   ├── activity/         # audit log view, charts, delivery
    │   └── approvals/        # phone approval screen
    ├── api/                  # GENERATED client and query hooks; never edited by hand
    ├── crypto/
    │   ├── client.ts         # the only way the page talks to the worker
    │   ├── worker.ts         # the crypto Web Worker (Comlink)
    │   ├── keys.ts           # unlock, working keys, wrap and unwrap
    │   ├── chunks.ts         # AES-GCM chunks and their AAD
    │   └── vectors/          # known-answer test vectors
    ├── sw/service-worker.ts  # streaming, downloads, push, app-shell cache
    ├── live/                 # WebSocket client and event → action map
    ├── state/                # Zustand stores: uploads, selection, lock
    ├── ui/                   # design-system components on React Aria
    ├── styles/               # tokens.css, Tailwind entry
    └── test/                 # MSW handlers, helpers
```

**Import rules (lint-enforced):** a feature may import from `ui/`, `api/`, `crypto/client.ts`, `state/` and `live/`, never from another feature. Only `crypto/client.ts` may import the worker.

## 11. Testing

| Layer | Tools | Covers | When |
| --- | --- | --- | --- |
| Unit | Vitest | Chunk encryption and AAD, key wrapping, range-to-chunk maths, stores, reducers | Every save (watch) |
| Component | Vitest + Testing Library + MSW | Each screen against a fake API, including 401, step-up, 423 and 429 handling | Every save |
| End-to-end | Playwright against the full Docker stack | Setup, passkey, authenticator code, approval, unlock, upload, play and seek, share in a fresh browser context, bin restore, every lock kind | Before merging each feature |
| Production build | Playwright against Caddy with the strict CSP | CSP and Trusted Types breakage | Before each release |

- **Known-answer crypto tests** in `src/crypto/vectors/`: fixed keys, nonces and inputs with expected outputs. hash-wasm is checked against RFC 9106 Argon2id vectors.
- **The zero-knowledge test:** upload a file with a marker name and marker contents, record every request body, and fail if either marker reaches the server in plain form. It runs in every e2e pass.
- **Passkeys in tests:** a Playwright virtual authenticator via the Chrome DevTools Protocol (`WebAuthn.addVirtualAuthenticator`, `hasResidentKey: true`). It is Chromium-only and tests the wiring, not Face ID, so test on the real phone by hand in features 7–8.
- **TOTP in tests:** read the secret during setup and compute codes.
- **Accessibility:** an axe scan on every screen visited.
- **Against the design:** Playwright screenshots next to the picture of each board (`docs/spec/design/<Board>.png`) for review.
