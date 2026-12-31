---
name: software-design-philosophy
description: Use when designing a module, class, API or interface; when code feels complex, hard to change, or full of shallow wrappers and pass-through methods; when deciding whether to split or merge classes or functions; when handling errors and special cases; when writing or judging comments and names; or when asked "is this a good design?", "how should I structure this?", "why is this so complicated?". Based on John Ousterhout's A Philosophy of Software Design (deep modules, information hiding, complexity, red flags).
---

# Software design philosophy lens (John Ousterhout, *A Philosophy of Software Design*)

## Core idea

The main job of software design is to **manage complexity**: anything about a system's structure that makes it hard to understand or change. Complexity shows up in three ways:

- **Change amplification**: a simple change requires edits in many places.
- **Cognitive load**: a developer has to keep a lot in their head to make a change.
- **Unknown unknowns**: it's not obvious what you need to know or change (the worst of the three).

It has two causes: **dependencies** (code can't be understood or changed in isolation) and **obscurity** (important information isn't obvious). Complexity builds up from many small decisions, so it has to be resisted at every step. Work **strategically**: put a small, steady share of time (roughly 10–20%) into good design, rather than tactically doing whatever gets the current task done fastest.

The central tool is the **deep module**: a simple interface over a lot of useful functionality. A module's interface is the complexity it imposes on the rest of the system; its implementation is complexity hidden from everyone else. Good design keeps interfaces small and pushes complexity down into implementations.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Design a module, API, class or subsystem | **Design** |
| Judge existing design quality | **Review** |
| Reduce complexity in existing code | **Fix** |

---

## Mode 1 — Design

1. **Design it twice.** For any significant module or interface, sketch at least two radically different designs (and preferably three), then compare them on interface simplicity, generality, and efficiency. The first idea is rarely the best, and comparing options teaches you what matters.
2. **Write the interface comment first.** Before writing the implementation, write the comment that explains what the class/method does, its arguments, return value, side effects, exceptions and preconditions, at the level a caller needs. If it's hard to describe simply, the design is wrong. Fix the design, not the comment.
3. **Aim for depth.** Ask: what's the simplest interface that covers every current need? Hide as much as possible: data formats, algorithms, ordering, caching, retries, concurrency. The common case should need no extra knowledge (good defaults).
4. **Make it somewhat general-purpose.** The interface should be general enough to support several uses, while the implementation serves today's needs. Test with three questions: *What's the simplest interface that covers all my current needs? In how many situations will this method be used? Is the API easy to use for my current needs?* General-purpose interfaces tend to be deeper and hide more.
5. **Different layer, different abstraction.** Each layer should offer a different abstraction from the layers above and below. If adjacent layers have the same abstraction (pass-through methods, decorators adding little), the layering isn't earning its cost.
6. **Pull complexity downward.** When complexity is unavoidable, the module should absorb it rather than pushing it onto callers. Configuration parameters often push decisions up to people who know less; prefer computing sensible values automatically.
7. **Define errors out of existence.** Each exception a caller must handle adds interface complexity. Reduce the number of places exceptions must be handled:
   - redefine the semantics so the error case isn't an error (deleting a non-existent key is a no-op; substring with out-of-range indices clips);
   - **mask** exceptions at a low level (retry inside the transport layer);
   - **aggregate** exceptions so one handler covers many (one top-level handler per request);
   - **just crash** for rare errors where recovery isn't worth it (out of memory, corrupted internal state).
   Don't use this to hide errors callers really need to know about.
8. **Separate general-purpose and special-purpose code.** Push specialization up (into the UI/application layer) or down (into device-specific drivers), keeping the middle general. Eliminate special cases by designing the normal case to cover them (e.g., an empty selection instead of a "no selection" flag).
9. **Decide what matters, and minimise it.** Identify the few things that matter most in this design, make them prominent, and reduce how many things callers have to care about.

**Design output:** two or three alternative interfaces with trade-offs, the chosen interface with its interface comments, what it hides, and which errors it defines away.

---

## Mode 2 — Review (red flags)

Scan for these red flags. Each one is a symptom; trace it back to a dependency or obscurity cause. Full descriptions and fixes are in `references/red-flags.md`.

| Red flag | Signal |
|---|---|
| Shallow Module | Interface about as complex as the implementation; lots of tiny classes ("classitis") |
| Information Leakage | Same design decision (a file format, a protocol detail) reflected in several modules |
| Temporal Decomposition | Structure follows the order of operations (read → parse → write classes) rather than knowledge hiding |
| Overexposure | Callers must learn rarely used features to use common ones; no good defaults |
| Pass-Through Method | Method does little but call another with the same signature |
| Repetition | The same non-trivial code appears repeatedly |
| Special-General Mixture | Special-purpose code tangled into a general-purpose mechanism |
| Conjoined Methods | Two methods/pieces can't be understood independently |
| Comment Repeats Code | Comment says only what the code obviously says |
| Implementation Documentation Contaminates Interface | Interface comment describes implementation details callers don't need |
| Vague Name | Name too imprecise to convey useful information (`data`, `result`, `handle`, `mgr`) |
| Hard to Pick Name | Difficulty naming suggests the entity's purpose is muddled |
| Hard to Describe | A complete interface comment would have to be long |
| Nonobvious Code | Behaviour or meaning can't be understood with a quick read |

Also check:
- **Pass-through variables** threaded through many layers to reach one place (consider a context object, or rethink the layering).
- **Exceptions thrown more often than needed**, and too many distinct exception types.
- **Configuration parameters** that expose decisions the module could make itself.
- **Getters/setters by default**, which expose internal state; ask whether callers need it.
- **Inconsistency**: similar things done in different ways (names, patterns, error handling).
- **Event-driven or implicit flows** that are hard to follow: document who handles what.

**Review output:** for each red flag: where, evidence, the underlying cause (which dependency or what obscurity), and a fix that deepens the design. Rank by how much complexity each one imposes on others: interface problems before implementation problems.

---

## Mode 3 — Fix (reduce complexity)

1. **Deepen shallow modules.** Merge classes that share knowledge (information leakage) into one module that owns the decision. Combine shallow methods into one method with a richer contract. Delete pass-through methods: expose the lower layer directly, redistribute responsibilities, or merge the layers.
2. **Fix temporal decomposition.** Restructure around *knowledge*: one module owns the file format (both reading and writing), one owns the protocol.
3. **Bring together or split apart?** Combine code when pieces share information, are always used together, overlap conceptually, or are hard to understand separately. Separate general-purpose code from special-purpose code. **Split long methods only when it creates a clean abstraction**. If the pieces must be read together (conjoined), keep them together. Depth matters more than length.
4. **Shrink exception surface.** Apply define-out / mask / aggregate / crash, as in Design mode.
5. **Rewrite comments at the right level.** Interface comments: what and why, for callers. Implementation comments: what and why for tricky blocks, not how. Cross-module decisions: document them in one obvious place and reference it. Keep comments next to the code they describe, so they're updated together; don't put design rationale only in commit messages.
6. **Rename precisely and consistently.** One name per concept, never the same name for two concepts. If a good name won't come, revisit the design.
7. **Stay strategic while modifying.** After any change, the system should look as if it had been designed with that change in mind from the start. Don't bolt on the minimal patch if a small redesign would keep it clean.
8. **Performance**: measure first; find the critical path for the common case and make it simple and fast; remove special cases from it. Clean design and speed usually agree.

### Example: shallow → deep

```python
# Shallow: caller must orchestrate three tiny classes and know the file format
reader = FileReader(path); raw = reader.read_bytes()
parser = ConfigParser(); entries = parser.parse(raw, delimiter="=", comment="#")
cfg = ConfigMap(entries)
timeout = int(cfg.get("timeout") or "30")

# Deep: one module owns the format, defaults, and type conversion
cfg = Config.load(path)            # missing file -> empty config, not an exception
timeout = cfg.get_int("timeout", default=30)
```
The deep version hides the file format, parsing rules, missing-file handling and conversion, and gives callers one concept to learn.

---

## Where this lens disagrees with others (be explicit about it)

- **vs. Clean Code on function length:** small functions are fine, but splitting into many tiny functions that must be read together *raises* complexity. Judge by depth and independence, not line count.
- **vs. Clean Code on comments:** comments aren't failures. Interface comments describe abstractions that code can't express. Comments that only restate the code should go.
- **vs. TDD-as-design:** TDD focuses on getting features working; it can encourage tactical programming. Use tests as a safety net, but design deliberately (design it twice, interface comments first).
- **vs. layered/clean architectures:** every layer and interface must add a new abstraction. If an interface has one implementation and only forwards calls, it's probably a shallow module.

## Reference files

- `references/red-flags.md` — each red flag with an example, its root cause, and how to fix it.
- `references/principles.md` — the design principles in one list, plus guidance on comments, naming, consistency, obviousness and the book's views on software trends (OOP, agile, unit tests, TDD, design patterns, getters/setters).
