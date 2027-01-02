# 06 · UI screens

The design lives in a canvas of **70 screens**, all approved by the owner: https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX. The canvas calls each screen a **board**. The visual style is **9Drive-style glassmorphism**: a dark navy page with soft teal, indigo and sky glows, and frosted glass panels (`blur(25px)`). Tokens are in `05-frontend.md` §7.

**How to use this file**

- Every board has a picture with the same name: the board `Files` is `design/Files.png`. On the canvas, put `#artboard-Files` at the end of the link to open that board.
- **For words and layout, the picture wins** over this text. For rules (what is safe, what is allowed) the other spec files win. If a picture and a rule disagree, ask the owner.
- All sample data is fake but realistic: 5 free accounts, 26.6 GB of 59 GB, 3,214 files, Colombo/Sri Lanka (table in `00-README.md`). Use it for seed data and Storybook-style fixtures.
- Most pages are drawn 1440 px wide, phone boards are 390 × 844. The exact size is in the map below. Small windows are drawn together on one board, each with a grey line that says when it opens.

**Four boards have a new name.** `Alert` is now `PhoneApproval`, `Storage` is `MainPool`, `AddGoogle` is `AddAccount`, and the old `Main` is `Files`. **`Main` is now the Add files window.**

## Canvas map

| Row on the canvas | Board and picture | What it is | Size | Feature |
| --- | --- | --- | --- | --- |
| **First-time setup** | [`Setup`](design/Setup.png) | Setup 1 · owner account | 1280 × 780 | 3 |
|  | [`SetupPasskey`](design/SetupPasskey.png) | Setup 2 · passkey | 1280 × 780 | 7 |
|  | [`SetupAuthenticator`](design/SetupAuthenticator.png) | Setup 3 · authenticator app | 1280 × 780 | 3 |
|  | [`SetupCodes`](design/SetupCodes.png) | Setup 4 · recovery codes | 1280 × 780 | 3 |
|  | [`SetupPassphrase`](design/SetupPassphrase.png) | Setup 5 · vault passphrase | 1280 × 780 | 9 |
|  | [`SetupKit`](design/SetupKit.png) | Setup 6 · recovery kit | 1280 × 780 | 9 |
|  | [`SetupFinish`](design/SetupFinish.png) | Setup 7 · trusted device (the countries only when their check exists, D39) | 1280 × 780 | 8 |
| **Sign in and approve** | [`SignIn`](design/SignIn.png) | Strict sign-in | 1440 × 1041 | 3, 7, 8, 9 |
|  | [`PhoneApproval`](design/PhoneApproval.png) | Phone approval | 390 × 844 | 8 |
|  | [`SignInWrong`](design/SignInWrong.png) | Sign-in · wrong password or code | 1440 × 1041 | 3 |
|  | [`SignInLocked`](design/SignInLocked.png) | Sign-in · locked out | 1440 × 1041 | 6 |
|  | [`SignInCode`](design/SignInCode.png) | Sign-in · recovery code | 1440 × 1041 | 8 |
|  | [`Unlock`](design/Unlock.png) | Vault locked | 960 × 680 | 9 |
|  | [`UnlockBusy`](design/UnlockBusy.png) | Vault locked · making the key | 960 × 680 | 9 |
|  | [`UnlockWrong`](design/UnlockWrong.png) | Vault locked · wrong passphrase | 960 × 680 | 9 |
|  | [`UnlockKit`](design/UnlockKit.png) | Vault locked · recovery kit | 960 × 680 | 9 |
|  | [`UnlockFresh`](design/UnlockFresh.png) | Vault locked · new passphrase | 960 × 680 | 9 |
| **Your files** | [`Files`](design/Files.png) | All files | 1440 × 1614 | 10, 12 |
|  | [`FolderView`](design/FolderView.png) | Folder view | 1440 × 1264 | 10, 13 |
|  | [`NewFolder`](design/NewFolder.png) | New folder | 1440 × 925 | 10, 13 |
|  | [`Recent`](design/Recent.png) | Recent | 1440 × 1092 | 15 |
|  | [`Starred`](design/Starred.png) | Starred | 1440 × 921 | 15 |
|  | [`RecycleBin`](design/RecycleBin.png) | Recycle bin | 1440 × 972 | 15 |
|  | [`Search`](design/Search.png) | Search (Ctrl K) and filters | 1100 × 760 | 10 |
|  | [`FileWindows`](design/FileWindows.png) | Small windows for files | 1280 × 1245 | 10, 13, 15 |
|  | [`FirstRun`](design/FirstRun.png) | First run · connect accounts | 1440 × 800 | 11 |
|  | [`FirstFiles`](design/FirstFiles.png) | First run · no files yet | 1440 × 800 | 12 |
| **Open a file** | [`Preview`](design/Preview.png) | Open a file · video | 1440 × 900 | 14 |
|  | [`PreviewPdf`](design/PreviewPdf.png) | Open a file · PDF | 1440 × 900 | 14 |
|  | [`PreviewPhoto`](design/PreviewPhoto.png) | Open a file · photo | 1440 × 900 | 14 |
|  | [`PreviewNone`](design/PreviewNone.png) | Open a file · no preview | 1440 × 900 | 14 |
|  | [`PreviewDamaged`](design/PreviewDamaged.png) | Open a file · damaged file | 1440 × 900 | 14 |
| **Add files: the three ways** | [`Main`](design/Main.png) | Add files · 1 Normal | 1280 × 940 | 12, 13 |
|  | [`AddLeaveOut`](design/AddLeaveOut.png) | Add files · 2 Leave one side out | 1280 × 940 | 13 |
|  | [`AddChoose`](design/AddChoose.png) | Add files · 3 Choose a primary account | 1280 × 940 | 13 |
|  | [`ChangePlace`](design/ChangePlace.png) | Change where a file lives | 1280 × 940 | 13 |
|  | [`UploadPanel`](design/UploadPanel.png) | Uploads | 1280 × 1470 | 12, 13 |
| **Your accounts** | [`MainPool`](design/MainPool.png) | Main pool | 1440 × 1580 | 11, 13, 17 |
|  | [`AddAccount`](design/AddAccount.png) | Add a cloud account | 1440 × 1266 | 11 |
|  | [`AddMega`](design/AddMega.png) | Add a cloud account · MEGA | 1440 × 1025 | 11 |
|  | [`AccountWindows`](design/AccountWindows.png) | Small windows for accounts | 1280 × 1075 | 11, 13, 17 |
|  | [`AccountChanges`](design/AccountChanges.png) | When an account changes or closes | 1280 × 1830 | 13, 17 |
| **Sharing** | [`Share`](design/Share.png) | Share a file | 1440 × 1060 | 16 |
|  | [`SharedLinks`](design/SharedLinks.png) | Shared links | 1440 × 1408 | 16 |
|  | [`Recipient`](design/Recipient.png) | Recipient · password | 720 × 730 | 16 |
|  | [`RecipientEmail`](design/RecipientEmail.png) | Recipient · email check | 720 × 730 | 16 |
|  | [`RecipientOpen`](design/RecipientOpen.png) | Recipient · opened | 720 × 730 | 16 |
|  | [`RecipientView`](design/RecipientView.png) | Recipient · view only, with watermark | 720 × 730 | 16 |
|  | [`RecipientLocked`](design/RecipientLocked.png) | Recipient · locked | 720 × 730 | 16 |
|  | [`RecipientExpired`](design/RecipientExpired.png) | Recipient · ended | 720 × 730 | 16 |
|  | [`RecipientRevoked`](design/RecipientRevoked.png) | Recipient · turned off | 720 × 730 | 16 |
| **Security and activity** | [`Security`](design/Security.png) | Security center | 1440 × 2108 | 3, 5, 6, 7, 9, 17 |
|  | [`Activity`](design/Activity.png) | Activity and alerts | 1440 × 1596 | 4, 5, 17 |
|  | [`SecurityWindows`](design/SecurityWindows.png) | Small windows for security | 1280 × 1912 | 3, 6, 7, 9, 17 |
|  | [`StepUp`](design/StepUp.png) | Confirm with passkey | 960 × 660 | 7 |
|  | [`Messages`](design/Messages.png) | Messages the app shows | 1280 × 967 | 5 and later |
|  | [`Authenticator`](design/Authenticator.png) | Authenticator app · set up | 960 × 660 | 3 |
|  | [`AuthenticatorCodes`](design/AuthenticatorCodes.png) | Authenticator app · recovery codes | 960 × 660 | 3 |
|  | [`AuthenticatorReset`](design/AuthenticatorReset.png) | Authenticator app · reset | 960 × 660 | 3, 7 |
|  | [`AuthenticatorRemove`](design/AuthenticatorRemove.png) | Authenticator app · remove | 960 × 660 | 3, 7 |
| **On your phone** | [`PhoneSetup`](design/PhoneSetup.png) | Phone · Become the approver | 390 × 844 | 8 |
|  | [`PhoneUnlock`](design/PhoneUnlock.png) | Phone · Unlock | 390 × 844 | 9 |
|  | [`PhoneFiles`](design/PhoneFiles.png) | Phone · Vault | 390 × 844 | 10, 12 |
|  | [`PhoneRecent`](design/PhoneRecent.png) | Phone · Recent | 390 × 844 | 15 |
|  | [`PhoneShared`](design/PhoneShared.png) | Phone · Shared links | 390 × 844 | 16 |
|  | [`PhoneActivity`](design/PhoneActivity.png) | Phone · Activity | 390 × 844 | 4 |
|  | [`PhoneMore`](design/PhoneMore.png) | Phone · More | 390 × 844 | 8 |
|  | [`PhoneMainPool`](design/PhoneMainPool.png) | Phone · Main pool | 390 × 844 | 11, 13 |
|  | [`PhoneAddFiles`](design/PhoneAddFiles.png) | Phone · Add files | 390 × 844 | 13 |
|  | [`PhonePlay`](design/PhonePlay.png) | Phone · Play a video | 390 × 844 | 14 |
| **Shared parts** | [`SideMenu`](design/SideMenu.png) | Side menu | 270 × 720 | 1 |
|  | [`TopBar`](design/TopBar.png) | Top bar | 1150 × 66 | 1 |

Which route or dialog shows each board: `05-frontend.md` §5.

---

## Shared app shell

![Side menu](design/SideMenu.png)

![Top bar](design/TopBar.png)

Used on every page of the unlocked vault.

**Side menu** (`SideMenu`, glass panel, 24 px radius, `nav aria-label="Main menu"`):

- Logo: a shield with a keyhole in teal, "Enclave", and the tagline "Private cloud vault".
- **Vault status card:** "Vault unlocked · Auto-locks in 14:32" and a lock button (`aria-label="Lock vault now"`).
- **Vault:** All files · Recent · Starred · Shared links (badge `3`) · Recycle bin.
- **Protection:** Main pool · Security center (badge `1`) · Activity & alerts (badge `7`).
- **Main pool meter:** "45% · 26.6 GB of 59 GB · 5 free accounts". Teal is the storage pool, violet is the primary accounts.
- FolderView shows a **folder tree** under "All files" (Documents, Photos, Backups, Finance, Important video → Wedding 2024, Family trips → Ella 2026 and Kandy 2025, Drone clips).

**Top bar** (`TopBar`):

- Search field "Search your vault. It runs on this device, never on the server." with a `Ctrl K` hint. In a folder it says "Search in Important video. It runs on this device." Files also has a **Filters** button. Both open `Search`.
- Icon buttons: alerts bell (`Alerts, 2 unread`) and account menu. There is no theme button (Q9).
- **The bell and "Activity & alerts" in the side menu show the same number** (D38): the alerts that the owner has not seen. It is 0 again when `Activity` is opened, on all devices. The pictures show two different samples.
- Breadcrumb line under it (e.g. "Vault › All files", "Protection › Main pool").

**Phone layout:** the side menu becomes a bottom tab bar (Vault, Recent, Shared, Activity, More).

**Account chips** look the same everywhere: the account code (G = Google Drive, M = MEGA), a **star for a primary account**, and a dashed outline for a free account.

---

## 1 · First-time setup

![Setup screen](design/Setup.png)

**Purpose:** create the only owner. `/setup` works once. It can start again until the first code from the app is confirmed, then it is closed for good (D36). Seven steps with **Back** and **Continue**, "Step 1 of 7".

| Step | Board | What happens |
| --- | --- | --- |
| 1 | `Setup` | Email and owner password (typed twice). "This is only a backup way in. It always needs your authenticator code too." Alerts go to this email |
| 2 | `SetupPasskey` | **Create passkey** (fingerprint, face or PIN) and give it a name, or **Use a security key instead**. Tip: add a second one later |
| 3 | `SetupAuthenticator` | QR code, the text key for apps that can't scan, then the 6-digit code. **Check code and continue** |
| 4 | `SetupCodes` | The 10 recovery codes, shown only now. **Download**, **Print**, **Copy**, and the checkbox "I saved these somewhere safe" |
| 5 | `SetupPassphrase` | The vault passphrase, typed twice, with a strength line ("Strong · 5 words · 32 characters"). The key is made in this browser with Argon2id (256 MB, 3 passes) |
| 6 | `SetupKit` | The recovery kit: recovery key, vault fingerprint, **Print**, **Download**. The owner types the last two groups back, and only then goes on ("It matches. Your kit works.") |
| 7 | `SetupFinish` | This browser becomes the trusted approver. **The allowed countries in the picture must not be shown before their check exists** (D39). **Finish and connect an account** opens the first-run page |

**API:** `GET /setup`, `POST /setup`, `POST /security/totp`, `POST /security/totp/confirm`, `POST /vault/recovery-kit/downloaded|verified`.

---

## 2 · Sign in

![SignIn screen](design/SignIn.png)

**Purpose:** the strict 3-step sign-in on one screen, with numbered step cards. Step 3 is the `/unlock` route.

**Header:** Enclave logo, "Encrypted connection · drive.yourdomain.com", and the line "Strict sign-in · 3 checks before anything decrypts".

**Hero:** H1 "Only you get in. Every attempt gets reported."

**Step 1 of 3, "Verify it's you":**

- Primary button **Sign in with passkey**, and secondary **Use a security key**.
- Divider "or password + authenticator code".
- Fields: **Your email**, **Owner password** and **6-digit code from your authenticator app**. Button **Continue**. All are sent together (Q12). The email is not in the picture yet: it was decided later (D36).
- Warning line: "5 attempts left, then this IP is locked out for 15 min. Every failure is logged and sent to you as an alert." Both numbers come from `GET /auth/tries`, before the first try (D39).

**Step 2 of 3, "Approve this new device"** (status chip "Waiting for phone"):

- "This browser hasn't signed in before, so a request went to your iPhone. Tap the same number there."
- A big number, **47**, labelled "Number to tap on your phone", and a countdown "Request expires in 1:48".
- Facts: this device, location, IP address.
- Link **Phone not nearby? Use a recovery code**. Note: "Known devices skip this step for 30 days. You can change that in Security center."

**Step 3 of 3, "Unlock your vault":**

- Field **Vault passphrase**. "Your key is made right here with Argon2id (256 MB, 3 passes). The passphrase and the key are never sent to the server."
- Checkbox **Lock again after 15 min idle** (on). Primary **Unlock vault**. Link **Forgot your passphrase? Use your recovery kit**.
- Footer: "Without this passphrase or your recovery kit, nobody can read your files. Not Google, not MEGA, not whoever runs the server."

**Side panel, "Active protections on this vault":** Sign-in alerts to email + phone · Sessions end after 12 h · 5 tries / 15 min per IP. **Not before these checks exist (D39):** "Only Sri Lanka allowed" and "Tor exits blocked".

**The same screen in other states:**

| Board | When | What it says |
| --- | --- | --- |
| `SignInWrong` | A wrong password, code or passkey | "That did not match. 3 attempts left, then this IP is locked out for 15 min." Never which one was wrong. `401` with `tries_left` and `lock_seconds` |
| `SignInLocked` | 423, too many tries. The fifth wrong try itself hears it | "This IP is locked out", the time left (`lock_seconds`; after a reload from `GET /auth/tries`), and "Was it not you? Open Enclave on your phone and lock the vault everywhere." Step 2 says "Not reached" |
| `SignInCode` | "Phone not nearby? Use a recovery code" | One of the 10 recovery codes. "You have 8 codes left. Using one sends an alert to your email and phone." **Back to phone approval**. It always needs the password too. How many are left is shown only after the sign-in, because before it a stranger could read it (D36) |

States without their own board: the browser's passkey prompt, a blocked place (generic 403: a ban, later the country or Tor), and an approval that was denied or ran out. Show them in the same place and style as `SignInWrong`.

**API:** `GET /auth/tries`, `POST /auth/passkey/options|verify`, `POST /auth/password`, `POST /auth/device/request` + WebSocket, `POST /auth/recovery-code`, `GET /vault`.

### Phone approval

![PhoneApproval screen](design/PhoneApproval.png)

**Purpose:** the trusted phone confirms a new sign-in.

- **Notification:** "Enclave · now · New sign-in attempt · Chrome on Windows · Colombo, LK. Tap the number shown on that screen to approve."
- **App sheet:** "Sign-in request · today 10:41". H1 **Is this you?** Facts: device, location (approx.), IP, "Step 1: Passkey verified".
- "Tap the number shown on the sign-in screen", with three big buttons: **18 · 47 · 92**, grouped in a `fieldset`/`legend`.
- Danger button **No, it's not me. Block it**. Note: "Blocking bans that IP, signs out all your devices and locks your vault everywhere. A wrong number does the same. Approving alone opens nothing: that device still needs the vault passphrase."
- Countdown "Request expires in 1:48".

**API:** `GET /devices/approvals/{id}`, `POST /devices/{id}/approve` (+ passkey), `POST /devices/{id}/deny`.

---

## 3 · Unlock

![Unlock screen](design/Unlock.png)

**Purpose:** the vault locked itself, or another device locked it. The owner is still signed in, so only the passphrase is needed.

| Board | What it shows |
| --- | --- |
| `Unlock` | "It locked after 15 min idle." Vault passphrase, **Unlock vault**, **Use your recovery kit**, **Sign out** |
| `UnlockBusy` | "Making your key… 62%. This runs on your device and takes a few seconds." |
| `UnlockWrong` | "That passphrase did not open the vault. Check caps lock and try again." |
| `UnlockKit` | The recovery key from the printed kit, checked in this browser and never sent. "This is not one of your 10 recovery codes. Those help you sign in. They cannot open files." |
| `UnlockFresh` | After the kit worked: choose a new passphrase. Files are not uploaded again, and the same recovery kit keeps working |

**API:** `GET /vault`, `POST /vault/recovery`, `PUT /vault` (step-up).

---

## 4 · Your files

### All files (`Files`)

![Files screen](design/Files.png)

**Purpose:** the home screen of the unlocked vault.

- **Header:** H1 "All files". Buttons **New folder** and **Encrypt & upload** (primary, opens the Add files window).
- **Security alert banner** (`aria-label="Security alert"`, rose): "Blocked 5 sign-in attempts from Frankfurt, DE · 03:11" with the reason. Actions: **Review activity**, **Block IP permanently**. The place ("Frankfurt, DE") only when the country check exists, until then the IP address (D39).
- **Stat cards:** Encrypted files **3,214** ("File names are hidden too") · Main pool **26.6 GB** ("of 59 GB · 5 free accounts") · Share links **3 active** ("All locked · 1 ends tomorrow").
- **Folders** ("Folder names are encrypted too"): Documents 842 files · Photos 2,077 · Backups 37 · Finance 214 · Important video ("44 videos · on Drive · Main") · a **New folder** tile.
- **Recent files table:**
  - Legend "G = Google Drive · M = MEGA · star = primary account". Sort "Modified · newest first", plus list and grid buttons.
  - Columns: Name (with folder) · Protection · Stored on · Size · Modified · Actions (`More actions for <name>`, opens the file menu in `FileWindows`).
  - Protection: "Encrypting · 64%", "Uploading pieces · 82%", **E2EE**, **Link**, and the orange **No backup** for a file with only one copy.
  - Stored on:

    | Chips | Meaning |
    | --- | --- |
    | G3 G4 M1 | 3 pieces in the storage pool |
    | ★ G2, M1 | Kept on Drive · Office, with a backup in the storage pool |
    | ★ G1, ★ G2 | The storage pool is left out: a full copy on each primary account |
    | ★ G2 | Kept on Drive · Office without a backup |

- **Details panel** (`aria-label="File details"`) for the selected file:
  - "Preview decrypts only in this browser", file name, type, size, **Share**, **Download** and More.
  - Encryption: Cipher "AES-256-GCM · 4 MiB chunks"; File key "Unique · vault-wrapped"; Name on cloud "c9f1…77e2.bin"; Integrity "Verified 2 min ago".
  - **Where it lives:** the accounts, a **Change** button (opens `ChangePlace`), and one sentence: "Any 2 of the 3 pieces open it. It follows its folder, Documents: the normal way."
  - Sharing: "1 link · password protected · 23 h left · 0 of 3 downloads".
- **Transfers** ("2 active"): "Encrypting on this device…", "Uploading encrypted pieces to Drive · Pool B and MEGA · Free", "Saved on 3 accounts". Button **Open uploads**. Footer: "Unencrypted bytes never leave this browser."

**API:** `GET /folders/{id}/children` (`id=root`), `GET /files/{id}/manifest`, `GET /accounts`, `GET /uploads` + WebSocket progress, `GET /shares`, `GET /activity/summary` (banner).

### The first time (`FirstRun`, `FirstFiles`)

![FirstRun screen](design/FirstRun.png)

- `FirstRun`, while no account is connected: "Your vault is ready. Now give it space." Step 1 **Add Google Drive** (connect 2), step 2 **Add MEGA** (connect 1). A hint about primary accounts, with **See Main pool**. "0 of 3 accounts connected. You can add files when 3 are ready."
- [`FirstFiles`](design/FirstFiles.png), when the accounts are ready but the vault is empty: "Drop your first files here", **New folder**, **Encrypt & upload**.

### Folder view (`FolderView`)

![FolderView screen](design/FolderView.png)

- H1 **Important video** with the chips "★ Drive · Main + backup" and "Passkey to open". Buttons **New folder** and **Encrypt & upload here**.
- **Folders inside · 3** ("Nest as deep as you like · drag to move"): Wedding 2024 and Family trips ("Follows this folder"), Drone clips ("Own rule · Drive · Office").
- **Move banner** (`aria-label="Files being moved"`): "Moving 3 files to match this folder's new rule · 40% · 110 MB left · files stay encrypted the whole way · old copies are removed only after the new ones are checked", with **Pause**.
- **Files in this folder · 8.** Columns: Name · Stored on · Size · Modified · Actions. A moving file says "Moving → M1 · 40%" or "Queued → M1".
- **Folder settings** panel:
  - **Where this folder's files live:** **Same as the vault** (normal: 3 pieces, storage pool first) · **Leave one side out** (then: primary accounts or storage pool) · **Choose a primary account** (selected here: Drive · Main) with **Keep a backup in the storage pool** (on).
  - One sentence says what the choice means: "Every video keeps one full copy on Drive · Main and one in the storage pool. If Drive · Main closes, nothing is lost. Uses 4.0 GB of the main pool." With the backup off it warns: "No backup. If Drive · Main closes, these videos are gone for good."
  - **Folders inside follow this rule** (on): "Drone clips has its own rule, so it is skipped."
  - **Ask for passkey to open** (on) · **Hide from Recent** (off).
  - **Save folder settings** (step-up).

**API:** `GET /folders/{id}/children`, `GET /folders/tree`, `POST /storage/preview`, `PUT /folders/{id}/rule`, `PATCH /folders/{id}`, `POST /moves/{id}/pause|resume`, WebSocket `move.progress`.

### New folder (`NewFolder`)

![NewFolder screen](design/NewFolder.png)

- "Folder names are encrypted too. Google and MEGA only ever see random IDs." **Folder name**.
- **Create inside:** the folder tree as radios. Preview: "Will be created at Vault › Important video › Raw footage".
- **Where its files are saved:** **Same as Important video** (Recommended: "Drive · Main + backup in the storage pool. Changes to the parent apply here too.") · **Same as the vault** · **Choose for this folder** (one of the three ways, only for this folder).
- **Ask for passkey to open** ("On because Important video has it.") · **Hide from Recent** (off).
- "Moving a folder never re-uploads its files, unless the new place has a different storage rule. Then they move in the background."
- **Cancel** · **Create folder**.

**API:** `GET /folders/tree`, `POST /folders`.

### Search and filters (`Search`)

![Search window](design/Search.png)

- Opens with **Ctrl K**, the search field or **Filters**. Filters: kind (PDF, Photo, Video, Folder, Other), where it lives (Storage pool, Drive · Main, Drive · Office), changed (Today, Yesterday or later).
- Each result says where the file lives: "Storage pool", "Drive · Office + backup", "Drive · Office, no backup", "Drive · Main and Drive · Office".
- Footer: "Search runs on this device. Your words are never sent." Keys: ↑ ↓ to move, Enter to open, Esc to close.

**API:** none while typing. The index is made in the browser from `GET /folders/tree` and the file lists.

### Small windows for files (`FileWindows`)

![Small windows for files](design/FileWindows.png)

| Window | Opens when | What it does | API |
| --- | --- | --- | --- |
| File menu | ⋯ on a file | Open · Download · Share · Star · Rename · Move to another folder · Change where it lives · File facts · Move to recycle bin | |
| Move | "Move to another folder" | Pick a folder. If that folder has another rule: "It will be stored somewhere else", and **Move here** needs the passkey. If not: "The file stays where it is stored now." | `PATCH /files/{id}`, `PATCH /folders/{id}` |
| Rename | "Rename" | The new name is encrypted on this device first | `PATCH /files/{id}` |
| In the bin | A file is deleted | "Moved to the recycle bin", with **Undo**. Closes by itself | `DELETE /files/{id}`, `POST /bin/{id}/restore` |
| Delete forever | In the recycle bin | "Its key is destroyed first, so no copy can ever be opened again. You cannot undo this." Passkey | `DELETE /bin/{id}` |
| Empty bin | "Empty bin" | "Delete all 6 items forever?" Passkey | `DELETE /bin` |
| Clear history | On Recent | "Only the list is removed. Your files stay where they are." | `DELETE /recent` |
| Folder with a passkey | Opening a locked folder | "This folder needs your passkey each time you open it." | folder passkey |
| Broken rule | A folder is moved into itself | "That folder cannot go there", **Pick another folder** | 409 |

### Recent (`Recent`)

![Recent screen](design/Recent.png)

- H1 "Recent". Button **Clear history**. Tabs: All · Opened · Uploaded · Edited · Shared.
- **Keep history** (on): "Your history is encrypted with your vault key, so the server only stores scrambled entries. Turn off "Keep history" and nothing new is recorded here. Security events still go to the audit log."
- **Timeline** grouped Today / Yesterday / Earlier this week. Each row: time · file · what happened · folder · device. Examples: "You previewed it · decrypted on this device", "You created a share link · ends in 23 h", "Opened through your share link · Colombo, LK", "You moved it here from Documents", "You renamed it from scan_0042.pdf".

**API:** `GET /recent` (decrypt in the worker), `POST /recent`, `DELETE /recent`.

### Starred (`Starred`)

![Starred screen](design/Starred.png)

- "Star any file or folder. Stars are saved inside your encrypted vault, so they follow you to your other devices."
- **Folders** and **Files** ("8 starred · previews decrypt only when you open them") as cards with name, type, size, folder and badges (E2EE, Link, the primary account if it has one). Each has a remove-star button.

**API:** `GET /starred`, `PATCH /files/{id}` and `PATCH /folders/{id}` (star).

### Recycle bin (`RecycleBin`)

![RecycleBin screen](design/RecycleBin.png)

- Buttons **Restore all** and **Empty bin** (step-up).
- "Deleted files stay encrypted for 30 days, then are gone for good. After 30 days each file's key is destroyed and its pieces are erased from Google Drive and MEGA. Even a copy left behind in a provider's own trash can never be opened again."
- **Deleted items** ("6 items · 1.6 GB", "Erased soonest first"): Name (origin) · Deleted (when, by whom, device) · Size · Erased in · **Restore**, Delete forever.
- **Bin settings** (passkey): **Keep deleted items for** 7 / **30** / 90 days · **Passkey to delete forever** (on) · **Mass-delete guard** (on: "If 50 or more files are deleted within 10 minutes, deleting pauses and you get an alert.") · **Empty provider trash too** (on).
- **Erased in the last 30 days:** items, keys destroyed, pieces removed, last erase. Link **See it in the audit log**.

**API:** `GET /bin`, `POST /bin/{id}/restore`, `POST /bin/restore-all`, `DELETE /bin/{id}`, `DELETE /bin`, `GET|PUT /bin/settings`, `GET /bin/erased-summary`.

---

## 5 · Open a file

![Preview screen](design/Preview.png)

A full-screen dark viewer. Header: back, file name, folder and size, star, **Share**, **Download**, and a button for the file facts. Footer: **Previous**, "3 of 2,077 in Photos", **Next**. Side panel **File facts**: type, length or pages, size, added, last check, **Where it lives** with each account and what it holds ("Piece 1", "Full copy", "Backup copy"), and the share link if there is one.

| Board | Shows |
| --- | --- |
| `Preview` | A video: play, seek, time, sound, speed 0.5× to 2×, full screen. "Decrypted as you watch. Ready up to 2:40." |
| `PreviewPdf` | A PDF with pages and zoom. This one is kept on Drive · Office with a backup: "Either copy opens the file." |
| `PreviewPhoto` | A photo with zoom |
| `PreviewNone` | "No preview for this kind of file. Download it to open it. It is decrypted on this device while it downloads." |
| `PreviewDamaged` | "This file is damaged. Opening it needs 2 good pieces, and Enclave found only 1." Each piece with its state. **Check again**, **Open the activity log**. Nothing damaged is ever decrypted |

Videos play through the service worker. Images and PDFs use in-memory `blob:` URLs. On the phone: `PhonePlay`.

**API:** `GET /files/{id}/manifest`, `GET /files/{id}/segments/{n}` with `Range`.

---

## 6 · Add files

### The Add files window (`Main`, `AddLeaveOut`, `AddChoose`)

![Add files, the normal way](design/Main.png)

Opens from **Encrypt & upload** or when files are dropped on the page. "Files are encrypted in this browser before anything is sent." The rules behind it: `docs/2026-12-28-main-pool-design.md`, sections 1 and 5.

- **The files,** with "Add more files, or drop them here".
- **Where to save.** "One choice for all files here. It starts with the rule of this folder."

  | Way | Board | Text and controls |
  | --- | --- | --- |
  | **Normal** (Recommended) | `Main` | "Enclave picks accounts with free space. It fills the storage pool first and uses a primary account only when the pool is full." |
  | **Leave one side out** | `AddLeaveOut` | Two buttons: leave out **Primary accounts** or **Storage pool** |
  | **Choose a primary account** | `AddChoose` | A button for each primary account with the room left, and **Keep a backup in the storage pool** (on) |

- **Where it will go.** Both groups with every account, the room left, and what it gets: "Piece 1 · 600 MB", "Full copy · 1.2 GB", "Backup copy · 1.2 GB", "Only if the pool is full", "Left out", "Not used". The answer comes from `POST /storage/preview`, never from code in the browser.
- **How safe it is:**

  | Choice | Text |
  | --- | --- |
  | 3 pieces | "Safe if any one account closes. Any 2 of the 3 pieces open the file." |
  | Storage pool left out | "Safe if one of them closes. Each account holds a full encrypted copy. If Google closed both, the file would be lost." |
  | One account, backup on | "Safe if Drive · Office closes. The storage pool keeps a second full copy." |
  | One account, backup off | A warning, "No backup": "If Drive · Office closes, this file is gone for good." |
  | It does not fit | "Not enough room", with the room that is left and the room that is needed. The button is blocked |

- **Space it takes:** "1.8 GB, 1.5 times the file".
- **Cancel** · "Google and MEGA only receive encrypted data." · **Encrypt & upload**. No passkey is needed.
- A way that is not possible is grey and says why (not drawn): "This needs 2 primary accounts", "You have no primary account yet".

**API:** `POST /storage/preview`, `POST /uploads` with the choice.

### Change where a file lives (`ChangePlace`)

![ChangePlace window](design/ChangePlace.png)

The same window for a file that is already saved. Opens from **Change** in the details panel or "Change where it lives" in the file menu.

- "It is in Vault › Documents and stays there. Only its place in the cloud changes." The way it has now is marked "Now, same as the folder". "This choice stays with the file, even if its folder changes later."
- Each account says what happens to it: "New: full copy", "New: backup copy", "Erased at the end", "Not used". Space: "4.8 MB · now 3.6 MB".
- **Move file** (step-up): "The server moves it, so you do not upload again." If no part has to move, the button is **Save choice**.

**API:** `POST /storage/preview`, `PUT /files/{id}/rule`, WebSocket `move.progress`.

### Uploads (`UploadPanel`)

![Uploads panel](design/UploadPanel.png)

- **Unfinished upload** after a refresh: "Go on with drone-footage.mov? It stopped at 38% when the page closed. Pick the same file again, and only the rest is sent. It is kept until tomorrow at 09:12." **Cancel upload** · **Pick the file**.
- **Uploading**, with **Pause all**. Each file shows its size and way, three steps (**Encrypt · Upload · Check**), one line of text, and **Pause** or **Resume** and remove. At the end: "Saved and checked on 3 accounts".
- **Needs your choice.** The file waits, and never goes to another account by itself:
  - "There is not enough room. Each pool account needs 8.0 GB free, and Drive · Pool A has 7.4 GB." **Use primary accounts too** · **Add a free account**.
  - "Drive · Office has 3.0 GB left of the 4 GB you allow." **Save it the normal way** · **Allow more on Drive · Office** (this one changes an account, so it asks for the passkey).
- Footer: "Keep this page open until the uploads finish." **Clear finished** · **Add files**.

**API:** `GET /uploads`, `POST /uploads`, `PUT /uploads/{id}/chunks/{n}`, `POST /uploads/{id}/complete`, `DELETE /uploads/{id}`, `PATCH /accounts/{id}`, WebSocket `upload.progress` and `segment.stored`.

---

## 7 · Main pool

### The Main pool page (`MainPool`)

![MainPool screen](design/MainPool.png)

**Purpose:** see and manage every cloud account, its label, and how normal files are kept.

- **Header:** H1 "Main pool". Buttons **Sync now** and **Add account**.
- **Summary**, "Stored across 5 free accounts · 26.6 GB of 59 GB": a bar with Storage pool 23.4 GB, Primary accounts 3.2 GB and Unused 32.4 GB. "Your files: 16.8 GB" and "Storage pool has room for about 14 GB more". Note: "Google and MEGA only receive encrypted pieces with random names, never your file names or contents."
- **Storage pool** ("3 accounts · 23.4 GB of 50 GB · filled first with normal files") and **Primary accounts** ("2 accounts · 3.2 GB of the 9 GB you allow · kept apart from the storage pool"). Each row: drag handle for the order inside its group, code, name, masked email, usage bar, status (**Healthy**, **Reconnect in 3 d**, downloads paused, not answering) and **Manage**.
- **How normal files are kept:** **3 pieces** (Recommended: "Any 2 open the file. Takes 1.5× its size.") or **2 full copies** ("One on Google, one on MEGA. Takes 2× its size."). A change opens a window in `AccountWindows` first.
- **Which account fills first:** **Order in the list** · Most free space · Take turns.
- "Losing one account never loses a file. Each piece goes to a different account, and MEGA holds at most 1 piece of any file."
- **Read other pieces when a download limit hits** (on).
- **Manage panel** (`aria-label="Manage account and integrity"`), here for Drive · Office:
  - Chips: Free account, Primary, Healthy. "Enclave uses 1.0 of 4 GB allowed".
  - **Use this account as:** **Storage pool** ("Filled automatically with normal files.") or **Primary account** ("Kept apart. Used when you choose it, or when the storage pool is full."). A new label opens a window in `AccountChanges` first.
  - **Account name** · **Use at most (GB)** · **Accept new files** (on: "Off stops new files here. Stored files stay.") · **Priority** "2nd of 2 primary accounts" with up and down buttons. **Save changes** (step-up).
  - Status Signed in · Kept as "Token, encrypted" · Google password "Not stored" · Last check. **Test connection**, **Reconnect**.
  - **Remove this account:** "What it holds moves to your other accounts first. Then it is disconnected. Nothing is lost." **Move files off & remove**.
- **Integrity check** card: "0 mismatches", last and next run. **Repair a bad piece from the other two** (on), **Run check now**.

**API:** `GET /accounts`, `PATCH /accounts/{id}`, `PUT /accounts/order`, `POST /accounts/{id}/check|reconnect|preview`, `DELETE /accounts/{id}`, `GET|PUT /storage/policy`, `GET /moves`, `GET /integrity`, `POST /integrity/run`, WebSocket `account.changed`.

### Add an account (`AddAccount`, `AddMega`)

![AddAccount screen](design/AddAccount.png)

- H1 "Add a cloud account · Free accounts work. Nothing to set up on the server." Steps: 1 · Choose provider → 2 · Connect → 3 · Check & save.
- **Provider cards:** **Google Drive** ("15 GB free per account. Add several.") · **MEGA** ("20 GB free. One free account per person.").
- **A · Google app credentials** (status "Saved", one-time setup): Client ID · Client secret (masked, **Replace**) · Redirect URI `https://drive.yourdomain.com/api/v1/accounts/google/callback` (**Copy**). "The secret is stored encrypted and never shown again." Link **How to create these (2 min guide)**.
- **B · Sign in to the account you want to add:** **Sign in with Google**. "Enclave can see only the files it creates, nothing else in that Drive."
  - **Use this account as:** **Storage pool** ("Best for an account made only for Enclave.") or **Primary account** ("Best for an account you use every day, like your main or office Drive.").
  - **Name this account** · **Use at most (GB)** ("Its 15 GB is shared with your Gmail and Photos, so keep Enclave's share small.") · **Accept new files right away** (on).
- **C · Check & save** (by itself after the sign-in): Signed in · Read storage space · Test upload & delete (1 KB) · Encrypt the access token ("Locked with the server key").
- Notes: what gets stored, and "Free accounts are fine. If this one closes, your files are safe on the others. Only a file you saved here with its backup turned off would be lost."
- **Cancel** · **Confirm with passkey & add**.

[`AddMega`](design/AddMega.png) is the same window for MEGA: MEGA email, password and 2FA code, **Test sign-in**, the same label, name and limit. "Only the login session, encrypted. Your MEGA password is not saved." It warns: "Keep to one free MEGA account. MEGA's terms do not allow one person to open several, and MEGA can close them."

The form for S4 keys (access key, secret key, endpoint, bucket) is not drawn, because S4 needs a Pro account and is not used now.

**API:** `PUT /accounts/google/client`, `POST /accounts/google/start`, `GET /accounts/google/callback`, `POST /accounts/mega`.

### Small windows for accounts (`AccountWindows`)

![Small windows for accounts](design/AccountWindows.png)

| Window | Opens when | What it says or does | API |
| --- | --- | --- | --- |
| Reconnect | A Google sign-in is about to end | "Google ends this sign-in in 3 days." **Later** · **Sign in to Google** | `POST /accounts/{id}/reconnect` |
| Remove: not yet | The pool would have fewer than 3 accounts | "Add another account first. A file needs 3 different accounts." **Add a free account** | `409 pool_too_small` |
| Remove: moving | There is enough room | "4.3 of 7.0 GB moved. Each piece is checked in its new place before the old one is erased." **Pause** | `DELETE /accounts/{id}`, `GET /moves` |
| MEGA limit | MEGA pauses downloads | "MEGA lets this free account download again in about 3 hours. Your files still open from the Google pieces." | status `downloads_paused` |
| Account is full | No room left on an account | "New files use your primary accounts until there is room, if you add them the normal way." **Add a free account** | |
| How normal files are kept | The owner picks "2 full copies" | "Files you already saved move too: 13.6 GB." The space they take now and will take. **Change and move** (passkey) | `PUT /storage/policy` |
| MEGA reminder | Every 2 months | "MEGA may close a free account that is not used for 3 months. Open MEGA and sign in once." **Remind me tomorrow** · **I signed in** | `POST /accounts/{id}/owner-signed-in` |

### When an account changes or closes (`AccountChanges`)

![When an account changes or closes](design/AccountChanges.png)

| Window | Opens when | What it says or does | API |
| --- | --- | --- | --- |
| Make primary: not yet | The pool has only 3 accounts | "A normal file needs 3 different pool accounts." **Add a free account** | `409 pool_too_small` |
| Make primary: ready | There is a 4th pool account | "Its 7.0 GB of pieces move to your other pool accounts first." **Make it primary** (passkey) | `PATCH /accounts/{id}` |
| Put into the pool | The label becomes "Storage pool" | "Files you chose for it stay there." It names every file that has to change. **Put into the pool** (passkey) | `PATCH /accounts/{id}` |
| Account not answering | 3 failed checks | "Your files still open, because 2 of the 3 pieces are enough. Nothing is moved until you decide." **This account is gone** · **Test connection** · **Reconnect** | `POST /accounts/{id}/check\|reconnect\|preview` |
| You start the repair | "This account is gone" | **Add a free account** (Recommended) or **Use my primary accounts**, each with what fits and what waits. "Do it soon. Until the repair ends, one more closed account would lose files." **Later** | `POST /accounts/{id}/gone` (passkey) |
| You start the repair, with room | The same, when a 4th pool account has room | One more choice: **Use my other pool accounts** | the same |
| Repair is running | After the start | "4.9 of 7.6 GB made again on Drive · Pool C. Each new piece is checked." **Pause** | `GET /moves` |
| A primary account closes | "This account is gone" on a primary account | "Files you kept on Drive · Office now open from their backup." New home: **The normal way** or another primary account. Lost files are listed by name. **Move files** (passkey) | `POST /accounts/{id}/gone` |
| Remove a primary account | "Move files off & remove" on a primary account | "Where should its files go?" The same two choices. **Move files** (passkey) | `DELETE /accounts/{id}` |
| Small repair | The weekly check found one damaged piece | "One piece was repaired. You do not have to do anything." | |

---

## 8 · Sharing

### Share a file (`Share`)

![Share screen](design/Share.png)

**Purpose:** create or edit a locked-down share link. This is a dialog over Files.

- **Header:** 'Share "Passport-scan.pdf"' · "PDF · 2.4 MB · end-to-end encrypted · stored as 3 pieces".
- **Explainer:** "The decryption key sits after the # in the link. Browsers never send that part to a server, so even your own server can't open the file."
- **Share link:** read-only field `https://drive.yourdomain.com/s/7Qm2xK#key=Gd8v…e1Zq` + **Copy link**.
- **Options:**
  - **Require a password** (on): "Send it through a different app than the link." Password field + **Generate**.
  - **Link expires:** 1 hour · **1 day** · 7 days · Custom.
  - **Limit downloads** (on), Maximum downloads **3**.
  - **View only, no downloads** (off).
  - **Recipient confirms their email** (off): "Only the address you enter can open it, after a one-time code."
  - **Alert me every time it's opened** (on).
  - **Watermark the preview** (off): "Shows the viewer's IP and time over the preview on their screen. It makes sharing screenshots risky, but it can be removed by an expert."
- **"What the recipient sees"** preview card, with **Open the full recipient page**.
- **"Active links"** ("3 links · all password-locked"), each with **Revoke**, plus **Revoke all links**.
- **Footer:** **Revoke this link** · "Changes apply instantly to anyone holding the link. Saving asks for your passkey." · **Cancel** · **Save link** (step-up).

**API:** `POST /shares` (step-up), `PATCH /shares/{id}`, `DELETE /shares/{id}`, `GET /shares/defaults`.

### Shared links (`SharedLinks`)

![SharedLinks screen](design/SharedLinks.png)

- H1 "Shared links". Button **Revoke all active links**.
- **Stat cards:** Active links · Opened today · Wrong passwords today ("Links lock after 5 wrong tries") · Closed in 30 days.
- **All links table:** tabs All / Active / Closed. Columns: File (created) · Protection (password, time, downloads, view only, email check) · Status (Active "Ends in 23 h", Used up, Expired, Revoked) · Used ("0 of 3", "14 views") · Last opened (time + city) · Actions (copy, edit, revoke for active; renew, delete record for closed).
- **Access log** for the selected link: "Every open, download and wrong password is recorded and sent to you as an alert." **Export**, **Edit link settings**, **Revoke this link**.
- **Defaults for new links** (passkey): **Strict links** (on: password and end date) · **Ends after** 1 hour / **1 day** / 7 days · **Max downloads** 3 · **Alert me on every open** (on) · **Lock after 5 wrong passwords** (on) · **Recipient confirms email** (off).

**API:** `GET /shares`, `PATCH /shares/{id}`, `DELETE /shares/{id}`, `POST /shares/revoke-all`, `GET /shares/{id}/access`, `GET|PUT /shares/defaults`.

### The recipient's page (`Recipient…`)

![Recipient page](design/Recipient.png)

A public page with no owner details. The key is read from `#key` in the browser. Footer on every state: "End-to-end encrypted. The key is in your link, so this server cannot open the file. Opening it is recorded for the owner."

| Board | When | What it shows |
| --- | --- | --- |
| `Recipient` | The link needs a password | File name (decrypted with the link key), type, size, "Expires in 23 h", "3 downloads left", **Decrypt & view** |
| `RecipientEmail` | The owner asked for an email check | Email, then the 6-digit code ("The code works for 10 minutes."), **Send a new code** |
| `RecipientOpen` | It is open | The preview, "Decrypted in this browser only", **Download** |
| `RecipientView` | View only, with the watermark | The preview with IP and time over it. "This link is for viewing only. It cannot be downloaded." |
| `RecipientLocked` | 5 wrong passwords | "The owner got an alert and can unlock it." |
| `RecipientExpired` | Time or downloads used up | "Ask the person who sent it to you for a new one." |
| `RecipientRevoked` | The owner closed it | "The file can't be opened with this link any more." |

**API:** `GET /s/{token}`, `POST /s/{token}/email-code`, `POST /s/{token}/unlock`, `GET /s/{token}/segments/{n}`.

---

## 9 · Security and activity

### Security center (`Security`)

![Security screen](design/Security.png)

**Purpose:** every sign-in method, rule, alert channel, device and key in one place.

- **Header:** H1 "Security center". Buttons **Sign out other devices** and **Lock vault everywhere**.
- **Score ring:** **92 of 100**, "Strong protection · 1 thing left to fix." Checklist: 2 passkeys + authenticator backup ✓ · New devices need phone approval ✓ · Sign-in alerts on email + phone ✓ · Country allowlist · Tor blocked ✓ (**not shown and not counted** before these checks exist, D39) · Storage keys encrypted, least access ✓ · **Recovery kit not verified** ✗ with **Verify recovery kit now**.
- **Sign-in methods** (**Add passkey**): each passkey and security key with **Remove** · **Authenticator app (TOTP)** "Fallback only. Always paired with your password." **Reset** · **Owner password** "Hashed with Argon2id. Never works on its own." **Change** · **Recovery codes** "8 of 10 left · each works once" (`GET /security`) **Regenerate**.
- **Login alerts**, "Sent within seconds. High-priority alerts bypass Do Not Disturb." (**Send test alert**):
  - Channels: Email **On** · Phone push **On** · Telegram bot **Connect** · Webhook **Set up**.
  - "Alert me when": Anyone signs in, even you ✓ · A sign-in fails or an IP gets locked out ✓ · New device, country or network (high priority) ✓ · A share link is opened ✓ · An API key is used from a new IP ✓ · Recovery kit downloaded or vault key changed ✓ · **A storage account stops answering** ✓ ("Also reminds you every 2 months to sign in to MEGA") · Daily security digest at 08:00 ✗.
  - Always on, so they have no switch here (D38): the tripwire, a used recovery code, a new owner password, a new authenticator, a background job that failed twice, and the limit for the whole account (D39). And "New device, country or network" says nothing about a country before the country check exists.
- **Encryption keys:** vault key fingerprint · key derivation · recovery kit state. Buttons **Verify recovery kit**, **Download again**, **Rotate vault key**, **Change passphrase**. "Rotating re-wraps each file's key with the new vault key. Nothing needs uploading again."
- **Strict login rules**, "Changing any rule needs your passkey.":
  - Passkey or security key required ✓
  - Lock out an IP after 5 failed tries (15 min, then 1 h, then 24 h) ✓. The numbers come from `GET /security`
  - New, without a switch (D39): after 10 wrong codes with the right password in 24 hours, codes from the app are refused for a while. A recovery code still works
  - Approve new devices from a trusted one ✓
  - Block Tor exit IPs ("Uses a daily-updated list of exit nodes") ✓. **Not shown before this check exists** (D39)
  - Leaked-password tripwire ✓
  - Re-confirm risky actions with passkey ✓
  - **Allowed countries:** Sri Lanka (removable chip) + **Add country**. **Not shown before this check exists** (D39)
  - **Session length** 4 hours / **12 hours** / 24 hours
  - **Auto-lock vault when idle** 5 min / **15 min** / 1 hour
- **Signed-in devices** ("3 active · 1 blocked today"): this device, others with **Sign out**, the **Trusted approver**, and a blocked one with **Ban IP** (feature 7). The IP of each comes from `GET /sessions`.
- **API keys** (**New key**): drawn, but built after Gate 4 (Q6). Leave this part out until then.

**API:** `GET|PUT /security`, `GET /security/score`, `POST /security/passkeys`, `DELETE /security/passkeys/{id}`, `POST /security/totp…`, `POST /security/backup-codes`, `PUT /security/password`, `GET|PUT /alerts/channels`, `GET|PUT /alerts/rules`, `POST /alerts/test`, `GET /sessions`, `DELETE /sessions/{id}`, `POST /sessions/revoke-others`, `POST /vault/lock-everywhere`, `POST /security/bans`, `/api-keys`.

### Small windows for security (`SecurityWindows`)

![Small windows for security](design/SecurityWindows.png)

Each one asks for the passkey before it saves.

| Window | What it does | API |
| --- | --- | --- |
| Verify recovery kit | Type the last two groups. The check runs only in this browser | `POST /vault/recovery-kit/verified` |
| Add passkey | Name, then this device, or a phone or security key | `POST /security/passkeys` |
| Change owner password | New password twice. "This is not your vault passphrase. It never opens files." | `PUT /security/password` |
| New password needed | After the tripwire: the old password opens only this window, and the new one must be different. The sentence "The old password no longer works" in the picture is not right any more (D36) | `PUT /security/password` |
| Change vault passphrase | Passphrase now, new one twice. Only the key wrapping changes | `PUT /vault` |
| Rotate vault key | Needs the passphrase **and** the recovery key from the kit. "Keep this page open until it ends." | `PUT /vault` |
| New API key | Name, folder, IP, end date. After Gate 4 (Q6) | `POST /api-keys` |
| Alert channel | Telegram or webhook. It turns on only after a test message arrives | `PUT /alerts/channels`, `POST /alerts/test` |
| Ban list | Banned addresses with **Unban**, and **Ban another address** | `GET\|POST /security/bans`, `DELETE /security/bans/{id}` |
| Add country | Pick a country. "Everywhere else stays blocked." **Not shown before the country check exists** (D39) | `PUT /security` |

### The passkey window and messages (`StepUp`, `Messages`)

![Confirm with passkey](design/StepUp.png)

- `StepUp` opens before every risky action: "Confirm it's you. This action needs your passkey again." It names the action, the file or account, and this device. **Use passkey** · **Use a security key**. "You will not be asked again for 5 minutes." The list of risky actions: `02-security-model.md` §6.

![Messages](design/Messages.png)

- `Messages` holds what every page can show:

| Message | When |
| --- | --- |
| New alert | A security event just happened. **Dismiss** · **Review** |
| Please wait | 423 or 429: "Try again in 14:32. We never say which check failed." |
| Changed somewhere else | Saving something that another device already changed. **Show the latest** |
| Leaving during an upload | "3 files are still uploading. If you leave, they stop here." **Leave page** · **Stay** |
| Approve your new phone | A phone asks for access and this computer is trusted: three numbers, **No, block it** |
| Locked from another device | "Your vault was locked everywhere." **Unlock again** |
| Signed out from another device | **Sign in again** |
| Too many deletes | The mass-delete guard. **Open the bin** · **It was me** (passkey) |
| Connection lost | "Your server is not answering. Uploads go on by themselves when it is back." **Try now** |

### Authenticator app (`Authenticator…`)

![Authenticator window](design/Authenticator.png)

| Board | What it does |
| --- | --- |
| `Authenticator` | QR code, text key, 6-digit code, **Turn on** |
| `AuthenticatorCodes` | The 10 new recovery codes, shown once. "Your old codes no longer work." |
| `AuthenticatorReset` | Before a reset: what stops working, and what does not change. **Reset and scan again** |
| `AuthenticatorRemove` | "Your owner password can no longer sign you in, because it always needs a code from the app." Refused without a passkey |

**API:** `POST /security/totp`, `POST /security/totp/confirm`, `DELETE /security/totp`, all behind step-up. Only in the first-time setup the first two need no passkey (D36).

### Activity and alerts (`Activity`)

![Activity screen](design/Activity.png)

- **Header:** H1 "Activity & alerts". Button **Export signed log**.
- **Chain card**, "Tamper-evident log · chain verified": "Every entry stores the hash of the one before it, so a deleted or edited entry breaks the chain." Button **Verify again**.
- **Blocked sign-in attempts:** a bar chart of the last 7 days, with **Table** to see the numbers.
- **Top blocked sources** with their state (Banned, Locked 24 h). **Manage ban list**.
- **Alert delivery (last 24 h):** each channel, "8 sent · all delivered · median 3 s", and the latest alert. **Alert settings**. An email that collects ten wrong sign-ins counts as one.
- **Audit log:** tabs All · Sign-ins · Blocked · Sharing · Files · Keys & settings. Range Today / **Last 7 days** / Last 30 days. Columns: Time · Event (title + detail) · Device & location · Result (OK, Allowed, Approved, Blocked, Failed, plus "Alerted") · Entry hash (`a91f…0c2e`). **Show older entries**.
- **The page makes the names and the groups** (D37). The log has one entry for each event, and for a file only its id. The page finds the name in the opened vault, and puts five equal entries together as "Wrong password ×5". "Blocked" shows every entry with this result.
- **"Alerted"** means that the alert for this entry was delivered (D38). While it waits, the page says nothing.
- **A blocked address has at most one more entry in 24 hours,** not one for each request (D39). The bar chart and "5 tries" count `login_attempt`.
- **Very many addresses share one entry an hour,** with the number of addresses and of tries (D39): "Very many addresses tried to sign in · 179 addresses, 712 tries". It has no location.
- **The location of an entry** is its IP address. `127.0.0.1` means the PC where Enclave runs. The country stays empty until the country check exists.
- Storage events are listed under "Keys & settings" **(proposed)**: label changed, account not answering, repair started and finished, account removed. One entry for each change, not one for each file.

**API:** `GET /audit`, `POST /audit/verify`, `GET /audit/export`, `GET /activity/summary`, `GET /alerts/unseen`, `PUT /alerts/seen`, `GET /alerts/delivery`, `GET|POST /security/bans`.

---

## 10 · On the phone

The installed web app (PWA), 390 × 844, with a bottom tab bar. `PhoneApproval` is in part 2.

| Board | What it shows |
| --- | --- |
| [`PhoneSetup`](design/PhoneSetup.png) | "Make this phone your approver" in 4 steps: Add to Home Screen, sign in with a passkey, approve it from the computer, **Turn on alerts** |
| [`PhoneUnlock`](design/PhoneUnlock.png) | The same as `Unlock` |
| [`PhoneFiles`](design/PhoneFiles.png) | Alert banner, folders, recent files. Each file says where it lives: "Storage pool", "Drive · Office" |
| [`PhoneAddFiles`](design/PhoneAddFiles.png) | The three ways, where the file goes, how safe it is and the space it takes |
| [`PhonePlay`](design/PhonePlay.png) | A video with seek and speed |
| [`PhoneRecent`](design/PhoneRecent.png) | The Recent list with its tabs |
| [`PhoneShared`](design/PhoneShared.png) | Active and closed links, with **Stop** |
| [`PhoneActivity`](design/PhoneActivity.png) | The audit log: Everything / Blocked |
| [`PhoneMore`](design/PhoneMore.png) | Main pool, Starred, Recycle bin, Uploads, Security center, this phone, its alerts ("They never show file names."), and the emergency buttons **Lock vault** and **Sign out all** |
| [`PhoneMainPool`](design/PhoneMainPool.png) | Both groups with their meters and states. "Tap an account to change its role. Saving asks for your passkey." |

---

## 11 · Notes for building

1. **API keys** are drawn (`Security`, `SecurityWindows`, and sample rows in `Activity`, `Recent` and `RecycleBin`), but they come after Gate 4 (Q6). Leave them out until then.
2. **Watermark:** drawn by the recipient page over a view-only preview. It is a deterrent, not a lock (Q4).
3. **Not on the approved canvas on purpose:** file versions (Q3), "Keep starred files on this device" (Q5), a light theme (Q9) and the S4 form.
4. **Build in the order of the features.** In feature 12 the Add files window has no "Where to save" yet. It comes in feature 13, because a control that does nothing is worse than none.
5. **The texts are approved.** Use them as they are. If a text must change, ask the owner.
6. **No page promises a check that does not exist (D39).** The country and Tor checks are built before anybody else can reach Enclave. Until then leave out: "Only Sri Lanka allowed", "Tor exits blocked", the countries in the setup and in the Security center, and both in the score.
