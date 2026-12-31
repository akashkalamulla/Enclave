---
name: clean-code
description: Use when reviewing, writing, or tidying code at the function and class level — naming, function size and arguments, comments, formatting, error handling, null handling, boundaries with third-party code, unit-test quality, or class cohesion. Triggers include "review this PR/file", "is this code clean", "make this readable", "code smells", "set coding standards before we start", and any request to clean up messy code, even when Clean Code (Robert C. Martin) is not named.
---

# Clean Code lens (Robert C. Martin, *Clean Code*)

## Core idea

Code is read far more often than it is written, so the main cost of code is the time other people (and future you) spend understanding it. Clean code reads like well-written prose: every name tells you why the thing exists, every function does one job at one level of abstraction, errors are handled without burying the main path, and tests are kept as carefully as production code. Leave every file a little cleaner than you found it.

This lens works at the **line, function, class and test** level. For module depth and interface design, pair it with `software-design-philosophy`; for system structure, `clean-architecture`.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Agree standards before writing code, or write new code well | **Design** |
| Find problems in existing code, review a PR | **Review** |
| Clean up code that has known problems | **Fix** |

---

## Mode 1 — Design (before writing code)

Settle these before the first file is written, and write the answers into the project's contributing guide or CLAUDE.md so they hold:

1. **Naming conventions.** Domain words come from the problem space (what the business calls it); technical words (Queue, Visitor, Factory) come from the solution space. One word per concept across the codebase (pick `fetch` or `get` or `retrieve`, not all three). Classes are nouns, methods are verbs.
2. **Function shape.** Each function does one thing, at one level of abstraction, and reads top-down (a caller sits above the functions it calls — the "stepdown" order). Aim for few arguments: zero to two is normal, three needs a reason, more means a missing object.
3. **Command–query separation.** A function either changes state or answers a question, not both.
4. **Error strategy.** Use exceptions (or the language's result type) rather than error codes the caller must remember to check. Decide which exceptions exist, at what layer they are caught, and what context they carry. Don't return null and don't accept null as a normal argument; use empty collections, optional types or a Special Case object.
5. **Boundaries.** Wrap third-party APIs behind your own small interface at the edge of the system so a library change touches one place. Write *learning tests* that pin down how the library behaves before relying on it.
6. **Tests.** Decide the test style now: fast, independent, repeatable in any environment, self-validating (pass/fail, no log reading), and written just before or alongside the code. One concept per test; a build-operate-check structure; a small domain-specific test helper language if setup gets long.
7. **Classes.** Size a class by its responsibilities, not its line count. You should be able to describe it in about 25 words without "and", "or", "but". High cohesion: most methods use most fields.
8. **System construction.** Separate building the object graph (main / composition root / DI container) from running it. Business objects never `new` their own collaborators that cross a boundary.
9. **Concurrency.** Keep concurrency code separate from business code, limit shared mutable data, prefer copies and immutable data, keep critical sections small.
10. **Simple design, in priority order:** runs all the tests → contains no duplication → expresses the programmer's intent → minimises the number of classes and methods. The fourth rule stops the first three from producing class explosions.

Deliver the design output as a short standards list plus one example function written to that standard in the project's language.

---

## Mode 2 — Review (find issues)

### Procedure

1. **Scope it.** Identify the files in play. For a large codebase, run the hotspot scan first so you read the worst code first:
   `python3 scripts/scan_hotspots.py <repo> --top 25`
   It lists long functions, long parameter lists, deep nesting, large files and (with git) files that change often. Treat its output as candidates, then read the code.
2. **Read like a newcomer.** For each function, ask: can I tell what it does from its name? Does its body stay at one level of abstraction? Would I need to scroll or keep many variables in my head?
3. **Walk the checklist** below. For the full catalogue with explanations and fixes, read `references/heuristics.md` (comments C1–C5, environment E1–E2, functions F1–F4, general G1–G36, names N1–N7, tests T1–T9).
4. **Confirm before reporting.** Each finding needs a location and the evidence. Don't report style preferences the project's formatter or linter already decides.
5. **Rank** by consequence: correctness risk (G2, G3, G4, G31, error handling) first, then change cost (duplication, wrong abstraction level, misplaced responsibility), then readability.

### Checklist (fast pass)

**Names** — Intention-revealing? Pronounceable and searchable? No type or scope encodings (`strName`, `m_`, `IThing` where the convention doesn't demand it)? Same word for the same concept everywhere? Does the name admit side effects (`getOrCreateSession`, not `getSession`)? Longer names for wider scopes?

**Functions** — Does one thing? One level of abstraction (no mixing `order.total()` with string-index arithmetic)? Flag arguments (`render(true)`) → split into two functions. Output arguments → return a value or make it a method on the object. More than 3 arguments → introduce an object. Hidden side effects? Switch on type repeated in several places → polymorphism, with the one switch hidden inside a factory. Dead functions?

**Comments** — Is the comment explaining *why* or warning about a consequence (good), or restating *what* the code says (noise)? Is it out of date? Commented-out code → delete it; version control remembers. Journal/attribution comments → delete. A comment explaining a confusing block → first try extracting a well-named function or variable; keep the comment if it carries intent the code can't.

**Formatting** — File reads top-down like a newspaper (headline first, details below)? Related things vertically close; variables declared near use; callers above callees? Consistent with the team's formatter?

**Objects vs data structures** — Objects hide data and expose behaviour; data structures expose data and have no behaviour. Hybrids (public fields plus business methods) get the worst of both. Chains like `a.getB().getC().doIt()` (train wrecks) break the Law of Demeter when the intermediates are objects rather than plain data.

**Error handling** — Error codes threaded through return values? Empty or swallowing catch blocks? Exceptions without context (operation, input, cause)? Exception types designed around the caller's needs (one wrapper type for a noisy third-party API is often enough)? `null` returned or passed? Try blocks mixing the happy path with handling (extract the body into its own function)?

**Boundaries** — Third-party types (`Map`, SDK clients, ORM sessions) passed deep into the domain? Wrap them.

**Tests** — Missing tests for boundaries and near known bugs? Slow tests people stop running? Tests depending on each other or on order? Ignored/skipped tests (each is an unanswered question)? Unreadable setup? Multiple concepts per test?

**Classes** — Too many responsibilities (more than one reason to change)? Low cohesion (fields used by only a few methods → a class is hiding inside)? Base classes knowing about their subclasses? Inappropriate statics that should be polymorphic?

**General** — Duplication in any form (copy-paste, repeated switch/if chains, similar algorithms) — usually the single most important smell. Magic numbers. Negative or complex conditionals not wrapped in a named predicate. Hidden temporal coupling (calls that must happen in an order nobody enforces). Configurable values buried deep in low-level code. Boundary conditions handled in scattered `+1`/`-1` code.

### Report format

Start with a 3–5 line summary (overall health, top 3 themes), then findings:

```
### [HIGH] processOrder mixes four responsibilities
- Where: src/orders/service.py:42-180 (OrderService.process_order)
- Principle: Functions should do one thing (G30), one level of abstraction (G34)
- Evidence: validates input, computes tax, writes to DB, sends email in one 140-line body
- Why it matters: every change to tax rules risks breaking email; untestable without a DB
- Fix: Extract validate_order, compute_totals, persist_order, notify_customer; keep process_order as a 6-line coordinator. Effort: S
```

Severity: **CRITICAL** (likely bug or data loss), **HIGH** (correctness risk or big change cost), **MEDIUM** (slows every change in the area), **LOW** (readability polish).

---

## Mode 3 — Fix (clean it up)

1. **Get a safety net first.** If tests don't cover the code, write characterization tests that pin current behaviour (see the `legacy-code-change` skill for hard cases). Cleaning without tests is just editing and hoping.
2. **Work in tiny steps, tests green after each.** Commit often. Successive refinement: first make it work, then make it clean. Don't stop at "it works".
3. **Order that tends to pay off:**
   1. Rename for intent (cheapest, biggest readability gain, makes the next steps visible).
   2. Extract functions until each does one thing at one level; order them top-down.
   3. Cut argument lists: introduce parameter objects, split flag-argument functions, turn output arguments into return values.
   4. Separate error handling from the happy path; replace error codes and nulls.
   5. Remove duplication; give repeated conditionals a single named home.
   6. Split classes along their responsibilities and cohesion clusters.
   7. Delete dead code, commented-out code and redundant comments; rewrite surviving comments to explain *why*.
4. **Preserve behaviour.** Behaviour changes and cleanups go in separate commits so reviewers can see each.
5. **Show the result.** Give a before/after for the most important change and list what was changed and why.

### Example (Python)

Before:
```python
def proc(d, f):
    # check
    if d["qty"] > 0 and d["price"] > 0 and d["cust"] is not None:
        t = d["qty"] * d["price"]
        if f:  # apply discount
            t = t * 0.9
        db.save(d["cust"], t)
        return t
    return -1  # error
```
After:
```python
LOYALTY_DISCOUNT = Decimal("0.10")

def place_order(line: OrderLine, customer: Customer, apply_loyalty_discount: bool) -> Money:
    validate(line, customer)                     # raises InvalidOrder with context
    total = line.subtotal()
    if apply_loyalty_discount:
        total = total.less_percent(LOYALTY_DISCOUNT)
    orders.save(customer, total)
    return total
```
What changed: intention-revealing names, a magic number became a named constant, the `-1` error code became an exception, raw dicts became types, and a comment that only restated the code went away. The flag argument is still there. If callers always pass a literal, split it into `place_order` and `place_loyalty_order`.

---

## Don't over-apply

- **Tiny functions everywhere can make code harder to read.** If the pieces must be read together to make sense (conjoined functions), keep them together. Judge by total understanding cost, not line counts. `software-design-philosophy` argues this well, and the two books disagree here.
- **Interface comments are not failures.** A comment that states a function's contract, units, invariants or rationale carries information code can't. Remove comments that restate code; keep ones that add meaning.
- **Language idioms win over Java-era advice.** For example, the book's preference for wildcard imports (J1) is dated; follow the project's linter.
- **Don't refactor code that doesn't need to change.** Apply the lens hardest where people are actively working.

## Reference files

- `references/heuristics.md` — full smell/heuristic catalogue with what each means and how to fix it. Read it during a thorough review or when a finding needs a precise name.
- `scripts/scan_hotspots.py` — fast candidate finder (function length, parameters, nesting, file size, git churn). Run with `--help` for options.
