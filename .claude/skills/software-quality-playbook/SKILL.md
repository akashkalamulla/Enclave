---
name: software-quality-playbook
description: Use when asked for a full review or audit of an application or codebase, to "find all the issues", to plan and design a new application before building it, to write a technical design doc, or to fix a codebase across several concerns at once (code quality, architecture, domain model, data consistency, production stability, network performance). Coordinates the nine book-based lenses (clean-code, refactoring-code-smells, legacy-code-change, software-design-philosophy, clean-architecture, domain-driven-design, data-intensive-systems, production-readiness, web-network-performance) and settles their disagreements.
---

# Software quality playbook (coordinates the nine book lenses)

## What this skill does

It runs the right lenses in the right order for three jobs: **design before building**, **review an existing app**, and **fix it safely**. Each lens is a separate skill based on one book. When those skills are available, load the ones a step names and follow their detailed guidance. When one isn't installed, use the one-line summary in the lens map below and your own knowledge of the book.

## Lens map

| Lens (skill) | Book | Scale | Ask it about |
|---|---|---|---|
| `domain-driven-design` | Evans, *Domain-Driven Design* | Domain, contexts, model | What the business concepts are; boundaries between models/teams; aggregates and invariants |
| `clean-architecture` | Martin, *Clean Architecture* | System structure | Dependency direction; business rules isolated from frameworks/DB/UI; package cycles |
| `software-design-philosophy` | Ousterhout, *A Philosophy of Software Design* | Modules and interfaces | Deep vs shallow modules; information hiding; errors defined away; comments and names |
| `data-intensive-systems` | Kleppmann, *Designing Data-Intensive Applications* | Data | Data model, storage, replication, partitioning, isolation, races, derived data, schema evolution |
| `production-readiness` | Nygard, *Release It!* | Runtime | Timeouts, breakers, bulkheads, bounded everything, observability, deployment, versioning |
| `web-network-performance` | Grigorik, *High Performance Browser Networking* | Network/client | Round trips, protocols, caching, real-time transport, mobile |
| `clean-code` | Martin, *Clean Code* | Functions, classes, tests | Names, function shape, comments, error handling, test quality |
| `refactoring-code-smells` | Fowler, *Refactoring* | Code structure | Named smells and the safe refactoring sequences that remove them |
| `legacy-code-change` | Feathers, *Working Effectively with Legacy Code* | Change safety | Getting untested code under test; dependency breaking; sprout/wrap |

---

## Workflow A — Design before building

Goal: a short design doc (use `references/design-doc-template.md`) that the team can build from. Work top-down. Each step's output feeds the next.

1. **Understand the problem.** Users, key use cases, the business value, constraints (scale, latency, compliance, team size, deadline). Ask the user for anything critical you can't infer. Ask everything in one go, not one question at a time.
2. **Domain** (`domain-driven-design`): core vs generic subdomains; glossary (ubiquitous language); bounded contexts and context map; for the core: aggregates with invariants, entities, value objects, domain events. Decide honestly whether the domain warrants DDD. For simple CRUD, say so and keep it light.
3. **Architecture** (`clean-architecture`): use cases; components and the dependency rule; ports for every external dependency; packaging style; what's deferred; monolith vs services (default: a modular monolith with clean internal boundaries, unless there's a concrete reason to split).
4. **Module and interface design** (`software-design-philosophy`): for the 3–5 most important modules, design it twice; write interface comments first; check depth; define errors out of existence.
5. **Data** (`data-intensive-systems`): load parameters and latency percentiles; data model and store; system of record vs derived data; isolation needs per critical operation; replication and partitioning if scale requires; schema evolution policy; idempotency for anything retried.
6. **Production** (`production-readiness`): an integration-point table (timeout, retry, breaker, bulkhead, fallback); capacity and back pressure; steady state; observability; deployment and migration strategy; API versioning; security baseline.
7. **Client/network** (`web-network-performance`), if there's a web/mobile client or a latency-sensitive API: performance budget; critical-path round trips; protocol, CDN and caching plan; real-time transport choice; mobile strategy.
8. **Code and test standards** (`clean-code`, `refactoring-code-smells`, `legacy-code-change` Design mode): naming, function and error-handling conventions; testing approach (fast, isolated, injected dependencies); CI with refactoring-friendly practices (trunk-based, small commits).
9. **Risks and decisions log.** List the key decisions with the alternatives considered and why they were rejected.

Keep the doc proportional: a weekend tool gets one page; a payments platform gets the full template.

---

## Workflow B — Review an existing application

1. **Scope and inventory.** Languages, frameworks, entry points, size, how it's deployed, what hurts (ask the user what prompted the review).
2. **Run the scanners** (all are in this skill's `scripts/`; read their output as candidates, not verdicts):
   ```bash
   python3 scripts/scan_hotspots.py <repo> --top 25            # long/complex/duplicated code + git churn hotspots
   python3 scripts/dep_graph.py <src-root> --depth 2 [--rule "domain->infrastructure"]   # cycles, dependency rule, I/A/D
   python3 scripts/scan_resilience.py <repo>                   # timeouts, unbounded queries/caches, injection, secrets
   ```
3. **Review top-down, highest blast radius first:**
   1. **Runtime and data risk:** `production-readiness`, `data-intensive-systems` (outages, data loss, corruption, security).
   2. **Structure:** `clean-architecture`, `domain-driven-design` (dependency direction, misplaced business rules, model and boundary problems).
   3. **Module design:** `software-design-philosophy` (shallow modules, leakage, pass-throughs).
   4. **Code level:** `clean-code`, `refactoring-code-smells`, prioritising churn hotspots.
   5. **Client/network:** `web-network-performance`, if relevant.
   6. **Change safety:** `legacy-code-change` (test coverage of the hotspots; testability obstacles).
4. **Reconcile with the scanners.** Go through the scanner output line by line: every hit is either part of a finding or explicitly dismissed with a reason (e.g., "fetchall on a 12-row lookup table"). Low-severity hits are the easiest to lose.
5. **Deduplicate.** One root cause often shows up in several lenses (e.g., a 300-line controller is a Clean Code, Clean Architecture and DDD finding). Report it once, with each lens's angle in a line.
6. **Prioritise with severity × change frequency:**

| Severity | Meaning |
|---|---|
| CRITICAL | Can cause an outage, data loss/corruption, or a security breach |
| HIGH | Correctness risk, or a structural problem that makes most changes in an area slow or risky |
| MEDIUM | Slows work in a specific area; local design problems |
| LOW | Readability and polish |

   Within a severity level, rank by how often the code changes (git churn). Problems in frozen code can wait.
7. **Write the report** using `references/report-template.md`: executive summary (5 lines max), top 5 actions, findings by severity, then a phased fix plan.

---

## Workflow C — Fix

1. **Safety first** (`legacy-code-change`): before changing anything that isn't tested, add characterization tests at the narrowest pinch point. Use sprout/wrap if there's no time to get the old code under test.
2. **Fix CRITICAL runtime/data issues first**, even before structural work: timeouts, unbounded queries, races, injection, secrets. These are usually small, local changes.
3. **Restructure in small, behaviour-preserving steps** (`refactoring-code-smells` mechanics), steering toward the target design from `clean-architecture`, `domain-driven-design` and `software-design-philosophy`. One refactoring per commit; tests green at every step; structure commits separate from behaviour commits.
4. **Polish at the code level** (`clean-code`) as you touch each area. Don't spend a sprint on cosmetics in code nobody touches.
5. **Verify**: run the tests; re-run the scanners and compare; for performance work, measure before and after.
6. **Report** what changed, why, what's left, and the measured effect.

---

## When the books disagree

| Topic | Tension | Resolution |
|---|---|---|
| Function size | *Clean Code*: very small functions. *Philosophy of Software Design*: depth over length; tiny conjoined functions add complexity | Split when the piece has a name that hides real detail and can be understood alone. Keep code together when the pieces must be read together. Judge by total understanding cost. |
| Comments | *Clean Code*: comments mostly mean you failed to express it in code. *Philosophy*: interface comments are essential design artifacts | Delete comments that restate code; write interface comments (contract, units, invariants, why). Prefer a better name or extracted function over a "what" comment. |
| Interfaces and layers | *Clean Architecture*: interfaces at every boundary. *Philosophy*: pass-through layers and one-implementation interfaces are shallow | Put a boundary where the two sides change for different reasons or where you must test or swap a detail (DB, external services, frameworks). Elsewhere, use partial boundaries or none. |
| Exceptions | *Clean Code*: use exceptions, not error codes. *Philosophy*: reduce the number of exceptions | Both: use exceptions for real failures, but first redefine semantics so fewer cases are errors; handle them in few places. |
| TDD | *Clean Code*, *Legacy Code*, *Refactoring*: tests first or as a safety net. *Philosophy*: TDD can encourage tactical design | Use tests as the safety net always; design the abstraction deliberately (design it twice), then test-drive the implementation. Bug fixes always start with a failing test. |
| DRY | *Clean Code*/*Refactoring*: remove duplication. *Clean Architecture*: beware accidental duplication across actors | Merge duplicates that change for the same reason; leave look-alikes serving different actors or contexts separate. Rule of three before abstracting. |
| DDD ceremony | Full tactical DDD vs simple CRUD | Use rich models only in the core domain; transaction scripts or Smart-UI-style CRUD are fine for generic, simple parts. |
| Microservices | *Release It!* gives operational patterns for many services; *Clean Architecture* says services aren't architecture; DDD ties services to bounded contexts | Start with a modular monolith with clean component boundaries aligned to bounded contexts; extract a service only for independent scaling, deployment or team autonomy. Every extracted service gets the full stability pattern set. |
| Performance vs clean code | Clean structure vs optimisation | Write it clean, measure, then optimise the measured hot path. Network round trips and data access patterns usually matter far more than micro-optimisations. |

## Reference files

- `references/design-doc-template.md` — template for Workflow A, with a prompt under each section saying which lens fills it.
- `references/report-template.md` — template for Workflow B reports and the phased fix plan.
- `scripts/scan_hotspots.py`, `scripts/dep_graph.py`, `scripts/scan_resilience.py` — the three scanners (run each with `--help`).
