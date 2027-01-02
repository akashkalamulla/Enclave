# 11 · Open questions, inconsistencies and risks

These are places where the UI design and the written plans disagree, things that are not decided yet, and risks found while writing this spec. Each item has a **canonical answer** (what to build unless the owner decides otherwise) or a **recommendation**.

Status key:

- ✅ **Resolved in this spec:** build it this way.
- 🟡 **Recommendation:** the owner should confirm.
- 🔴 **Risk:** check before relying on it.

## A. UI and plan inconsistencies

| # | Issue | Where | Answer |
| --- | --- | --- | --- |
| Q1 ✅ | The UI says cloud tokens and sessions are "locked with your vault key". The plan says cloud credentials **can't** use the vault key, because background jobs run while the owner is signed out | AddAccount step C, AddMega | **Server key, envelope encryption** (D13). The approved canvas says it right: "Locked with the server key" |
| Q2 ✅ | The Storage "Placement policy" radio mixes *redundancy* (Split into 3 pieces) with *ordering* (Most free space, Round-robin, Priority order) | Storage screen, now `MainPool` | Answered by the main pool design (D26). Two controls for normal files: **How normal files are kept** (3 pieces · 2 full copies) and **Which account fills first** (order in the list · most free space · take turns). Backed by `storage_policy.default_mode` and `.ordering`. A folder or a file can have its own way (`storage_rule.way`) |
| Q3 🟡 | The UI shows **file versions** ("You saved a new version · v3", a "v3" badge), but versioning isn't designed anywhere | Recent, Starred | Leave versioning out of v1. The approved canvas has no version badge any more. If wanted later, add a `file_version` table (keep the last N versions, each with its own file key) after Gate 4 |
| Q4 🟡 | **"Watermark the preview"** (stamps the viewer's IP and time) is in the Share UI only | Share screen | Keep it as a recipient-side overlay drawn by the recipient page over view-only previews. The `share_link.watermark` column exists. Label it as a deterrent, not tamper-proof (the approved `Share` board says so) |
| Q5 🟡 | **"Keep starred files on this device"** (offline copies) conflicts with "the service worker never caches files" | Starred | Not in v1. The approved canvas does not show it. If built later: **ciphertext only** in Cache Storage or IndexedDB, keys never stored, everything wiped on sign-out or lock-everywhere |
| Q6 🔴 | **API keys** (e.g. `backup-script`: upload only to /Backups, IP allowlist, expiry) appear in the UI, data model and audit samples, but have no routes or build slot. **Zero-knowledge problem:** a script doesn't have the vault key, so it can't encrypt files the normal way | Security, Activity, Recent, RecycleBin | Build after Gate 4 as an extra feature. Design: a **drop-box key pair** (X25519 / HPKE). The vault holds the private key, wrapped by the vault key. The script gets only the public key and seals each file key to it. The browser later unwraps and re-wraps the file key under the file-wrapping key. Routes are proposed in `04-backend.md` §3.7. Until then, leave API keys out of the v1 screens, although the approved canvas draws them (`Security`, `SecurityWindows`, `Activity`, `Recent`, `RecycleBin`) |
| Q7 ✅ | The sign-in screen has a "recovery code" (phone not nearby), the backend plan has "backup codes" (authenticator lost), and the Security screen shows "Recovery codes · 8 of 10 left" | SignIn, Security, backend plan | **One set of 10 single-use recovery codes** for both cases. Don't confuse them with the **recovery key / recovery kit**, which unlocks the vault |
| Q8 ✅ | The backend plan lists "vault unlocked" as a reusable server dependency, but the server can't know the browser's vault state | Backend "Why FastAPI" | Dropped. The server guards sessions, step-up and folder passkeys; the vault lock is browser-only |
| Q9 🟡 | The header has a **light-theme toggle**, but only dark is designed | All shell screens | No toggle in v1, and the approved canvas has none; tokens allow a light theme later |
| Q10 ✅ | Build plan feature 2 says "the `users` table", but the data model has a single-row `owner` | Build plan | Use **`owner`** |
| Q11 ✅ | The Google redirect URI shown in the first design was `https://drive.yourdomain.com/oauth/google/callback`, but the API route is `/api/v1/accounts/google/callback` | AddAccount, API | Use the **API route**. The approved canvas shows it. The UI shows the URI built from `PUBLIC_ORIGIN`, e.g. `https://drive.yourdomain.com/api/v1/accounts/google/callback` |
| Q12 ✅ | The API lists `POST /auth/password` *then* `POST /auth/totp`. A two-step flow can reveal that the password was right before the code is checked | API, SignIn | One request carries **both** (the SignIn form already has both fields). If two calls are kept, the first must always answer "enter code", even for a wrong password, and decide only after the code |
| Q13 ✅ | "Rotate vault key": the backend plan says it "re-wraps every file key". The name and history keys are derived from the vault key too | Security, backend plan | Rotation also **re-encrypts names, stars and history** (small data). File contents are never re-uploaded |
| Q14 ✅ | "Lock again after 15 min idle" (unlock screen checkbox) versus "Auto-lock vault when idle" (Security select) | SignIn, Security | The same setting (`security_settings.idle_lock_minutes`); the checkbox just turns it on or off for this session |
| Q15 ✅ | The data model allows sharing a `folder_id`, but the UI only shares files | Data model, Share | **Files only in v1** |
| Q16 ✅ | Server session idle timeout (30 min) versus vault idle lock (15 min) | Backend, Security | Two different things. The session is the server cookie; the vault lock is the browser dropping keys. Both are configurable |

## B. Not yet decided or underspecified

| # | Topic | Recommendation |
| --- | --- | --- |
| Q17 🟡 | **First device and no phone yet.** Who approves new devices before a phone is trusted? | First-time setup marks the setup browser as the trusted approver. Until a phone is added, new devices can be approved from that browser or with a recovery code. Setup strongly prompts adding the phone |
| Q18 🟡 | **"Known VPN / proxy" detection.** GeoLite2 (free) gives countries, not VPN flags | The Tor exit list (free, daily) + the country allowlist, before anybody else can reach Enclave, not earlier (D39). Until then no page promises them. Optional later: MaxMind's paid anonymous-IP data or hosting-ASN lists. The approved canvas says what is really checked: "Block Tor exit IPs" |
| Q19 🟡 | **Client-side search at scale.** The index lives in memory after decrypting every name | Fine for tens of thousands of files (the mock has 3,214). Build it lazily after unlock with progress. Never persist it decrypted |
| Q20 🟡 | **Upload spool capacity.** Segments are up to 1 GiB, and several uploads can run at once | `SPOOL_MAX_BYTES` setting, 5 GB at most. Moves don't use the spool. When full, chunk uploads get `503` with `Retry-After` and the browser backs off. Wipe after verify |
| Q21 ✅ | **Free MEGA download quota versus 2-of-3 reads.** Each read needs 2 pieces of up to ~512 MiB | Answered by the main pool design (D29): a read takes only a small range of two pieces, from Google first and from MEGA only when it is needed. "Read other pieces when a download limit hits" stays as the fallback |
| Q22 🟡 | **Thumbnails and grid previews** | Not in v1. Later: generated in the browser, stored encrypted like any file |
| Q23 ✅ | **Password + code endpoint naming** (`/auth/password` vs `/auth/login`) | `/auth/password` (body: email + password + code, D36) |
| Q24 ✅ | **CSRF header name** | `X-CSRF-Token`. The server calculates the value from the session token (HMAC with a fixed name) and stores nothing (D36) |
| Q25 🟡 | **Argon2id parallelism in the browser** | `p = 1` (WASM is single-threaded); store the params with the vault so they can change |

## C. External risks (verify before relying on them)

| # | Risk | Notes and mitigation |
| --- | --- | --- |
| Q26 🔴 | **Google OAuth "Testing" status: authorizations expire after 7 days.** Google documents that, for apps in Testing, a test user's authorization and any refresh token expire seven days after consent | Either **publish the OAuth app "In production"** (needs real, reachable branding pages, including a privacy policy covering the `drive.file` data) or accept a weekly reconnect. `refresh_credentials` warns 3 days ahead ("Reconnect in 3 d"). **Decide before feature 11.** Otherwise every Google account needs a new sign-in once a week, and Enclave would show it as not answering |
| Q27 🔴 | **Provider terms of service.** Pooling several free accounts per person may conflict with Google's or MEGA's terms | Read the current terms. Redundancy limits damage if an account is closed, but don't rely on free accounts alone for irreplaceable data. If Google closed all accounts together, files kept as 3 pieces would be lost (`02-security-model.md` §12) |
| Q28 🔴 | **MEGA has no official Python SDK.** `async-mega-py` is a community library, so the MEGA API or login flow can change | Pin the version, keep it behind the adapter, add health checks and alerts, and prefer **S4** (S3-compatible, Pro plans) where possible (not now: there is no Pro account) |
| Q29 🔴 | **Web E2EE limit: a compromised server can serve malicious JS** | Minimal server, strict deploy hygiene, CSP and Trusted Types, monitoring. Future: signed builds the owner can verify |
| Q30 🔴 | **Version facts age.** Vite 8, React 19.3, Trusted Types support and iOS Web Push details were checked in Nov–Dec 2026 | Re-check versions and APIs at build time |
