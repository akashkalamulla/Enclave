# Enclave — Project Specification (read me first)

> **Status:** design complete. Feature 1 is built. What comes next: [`docs/plans/backend.md`](../plans/backend.md). These files are the single source of truth for building Enclave.
> **Owner:** Akash (solo developer; timezone Asia/Colombo).
> **Spec version:** 2026-12-28, with the main pool design worked in.

## What Enclave is, in one paragraph

Enclave is a **personal, self-hosted, zero-knowledge cloud vault**. One person (the owner) stores files across several **free Google Drive and MEGA accounts**. Together these accounts are the **main pool**, shown as one encrypted drive with a glass-style web UI. Each account is either in the **storage pool**, which fills by itself, or a **primary account**, which is kept apart. Every file and every file and folder name is **encrypted in the browser** before upload. Files are split into **2-of-3 erasure-coded pieces** (or kept as full copies) and spread across different accounts, so losing any one account loses nothing, unless the owner turned a file's backup off. The server only ever sees ciphertext and wrapped keys. Sign-in is deliberately strict: a **passkey** (or password + **authenticator-app code**), then **approval of new devices from the owner's phone by number matching**, then a **vault passphrase** that never leaves the browser. Every attempt is alerted and written to a **tamper-evident audit log**. The project was inspired by the open-source tool **9Drive**, but rebuilt with much stronger security.

## Who these files are for

- **An AI coding assistant or agent** that will help build the project: read everything, then follow `09-agent-instructions.md`.
- **The owner**, as a reference while building feature by feature and learning how each part works.

## How to read this spec

Read in order the first time. Later, jump to the file you need.

| # | File | What it answers |
| --- | --- | --- |
| 00 | `00-README.md` | What this is, the file map, the rules that never change |
| 01 | `01-product-overview.md` | The product: who it's for, goals, every feature, non-goals, inspiration |
| 02 | `02-security-model.md` | Threat model, zero-knowledge design, key hierarchy, strict sign-in, MFA, alerts, audit, limits |
| 03 | `03-architecture.md` | System diagram, components, and sequence diagrams for every main flow |
| 04 | `04-backend.md` | FastAPI backend: stack, data model, full API, storage adapters, placement, uploads, jobs |
| 05 | `05-frontend.md` | React frontend: stack, crypto worker, state, routes, streaming, design system, phone app, tests |
| 06 | `06-ui-screens.md` | Every approved screen (70): what it shows, what each control does, its picture and its board on the canvas |
| 07 | `07-build-plan.md` | The 18-feature build order in 4 gated phases, backend and frontend work per feature |
| 08 | `08-dev-environment.md` | Monorepo layout, Docker Compose (dev and prod), commands, secrets, CI |
| 09 | `09-agent-instructions.md` | Rules and workflow for an AI agent building this, plus `CLAUDE.md` starters |
| 10 | `10-decisions.md` | Decision log: every major choice and why (FastAPI not Django, React SPA not Next.js, …) |
| 11 | `11-open-questions.md` | Known inconsistencies between UI and plan, undecided items, risks, with recommendations |
| 12 | `12-glossary.md` | Every term used in this spec |
| — | `docs/2026-12-28-main-pool-design.md` | The approved design of the main pool: the rules for placing, moving and repairing files, with the reasons |
| — | `design/*.png` | A picture of every approved screen, named like its board on the canvas |

This folder is the only place where the spec is changed (since 2026-12-31). The first 15 pictures (`design/old/`) and the one-file copy (`ENCLAVE-FULL-SPEC.md`) are not in this repository, because both would mislead: the pictures show old rules, and a copy gets old.

## The rules that never change (non-negotiables)

These apply from the first line of code. If any instruction anywhere conflicts with these, these win.

1. **Zero-knowledge.** The server, workers, database and cloud providers never see plaintext file contents, file names, folder names, Recent history, the vault passphrase, the vault key or any file key. All of that is encrypted and decrypted **only in the browser**, inside one dedicated crypto Web Worker.
2. **Nothing key-shaped or decrypted is stored persistently in the browser.** That rules out `localStorage`, `sessionStorage`, IndexedDB, service-worker caches and logs. A refresh means unlocking again.
3. **Strict sign-in.** Passkey (or password + TOTP together), then new-device approval by number matching on a trusted phone, then the vault passphrase in the browser. There is no single-factor path.
4. **Every security-relevant event is written to the hash-chained audit log in the same DB transaction as the action, then alerted.** The audit table is INSERT-only. **One exception (D39):** tries to sign in from addresses without a place in the log are counted in the same transaction, and the log gets one joint entry for them.
5. **Risky actions need step-up:** a fresh passkey check within the last 5 minutes. Risky actions are sharing, deleting forever, adding storage, changing rules, security settings and key changes.
6. **Secrets live in files** (Docker secrets under `secrets/`), never in code, git, environment variables or the database.
7. **Never log** secrets, tokens, cookies, passwords, email addresses or file names.
8. **Losing any one cloud account must never lose a file.** The only exception is a file whose backup the owner turned off, after the screen said what that means. Every piece or copy of a segment goes to a different account, and at most one of them to MEGA. Moves always write and verify the new piece before deleting the old one.
9. **Build feature by feature** in the order of `07-build-plan.md`, in two rounds (D31): first the backend of every feature (migration, API and tests), then its screens. Nothing gets into `production` before the owner tested it in `dev` (D32). Everything runs in Docker.

## Live source documents (for humans; an AI tool may not be able to open these)

- Backend design plan (Claude Doc): https://claude.ai/artifact/DoaJPegoPo3WNsJUgenHos
- Frontend design plan (Claude Doc): https://claude.ai/artifact/8aQeRp54UTCYRZ6TQGXfEV
- **UI canvas, approved (70 screens). Build from this one:** https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX
- First UI canvas (15 artboards), replaced by the one above: https://claude.ai/artifact/QpqEtBXEjiEuMQFmyCZ7XE

This spec already contains everything in those documents, reconciled. Where they disagree, `11-open-questions.md` says which version this spec treats as canonical. The two plans and the first canvas are older than the main pool, so where they show the old storage rules, this spec is right.

## Example data used in the designs

The UI mockups use realistic but **fake** sample data. That covers 5 free accounts, 26.6 GB used of 59 GB, 3,214 files, Colombo/Sri Lanka locations, and file names like `Passport-scan.pdf` and `wedding-video.mov`. Use it for seed data and tests, never as real values.

| Account | Name | Label | Used |
| --- | --- | --- | --- |
| G3 | Drive · Pool A | Storage pool | 7.6 of 15 GB |
| G4 | Drive · Pool B | Storage pool | 7.0 of 15 GB, "Reconnect in 3 d" |
| M1 | MEGA · Free | Storage pool | 8.8 of 20 GB |
| G1 | Drive · Main | Primary account | 2.2 of the 5 GB the owner allows |
| G2 | Drive · Office | Primary account | 1.0 of the 4 GB the owner allows |
