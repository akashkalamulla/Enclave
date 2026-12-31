# Design principles and guidance

All paraphrased. Use this list as a checklist during design reviews.

## Design principles (summary list)

1. Complexity accumulates one small decision at a time, so small decisions count.
2. A design that only works today isn't finished. It also has to make tomorrow's change cheap.
3. Invest a little in design continuously (strategic, not tactical, programming).
4. Deep modules: a small interface over substantial functionality.
5. Make the most common use of an interface the easiest one.
6. When forced to choose, simplify the interface, even at the implementation's expense.
7. Somewhat general-purpose interfaces tend to be deeper.
8. Keep special-purpose code out of general-purpose mechanisms.
9. Each layer should offer an abstraction distinct from its neighbours.
10. Absorb complexity inside the module rather than pushing it to callers.
11. Remove error cases and special cases by redefining semantics where you can.
12. Compare at least two genuinely different designs before choosing.
13. Use comments for what the code itself can't make obvious.
14. Optimise for the reader, not the writer.
15. Grow the system in abstractions, not just in features.
16. Find what matters, keep it to as few things as possible, and make it prominent.

## Information hiding checklist

- What knowledge does this module hide? (data structures, algorithms, formats, policies, ordering, lower-level mechanisms)
- Is any piece of that knowledge also needed by another module? If so, there's leakage.
- Are private fields exposed via getters/setters by default? Each accessor is interface.
- Can the module make a decision itself instead of asking callers (defaults, auto-tuning)?
- Within a class, are there internal methods that also leak details to each other? Minimise the places each variable is used.

## Comments

**Why comments matter:** they capture designer intent that code can't express: abstractions, rationale, units, invariants, what happens at the edges. Without them, readers have to reverse-engineer intent, which raises cognitive load and creates unknown unknowns.

**The four excuses and the answers:**
- "Good code is self-documenting." Code can't express rationale, intent, units, or the contract's informal aspects.
- "No time." Writing comments is a small fraction of development time and saves readers far more.
- "Comments go stale." Keep them next to the code; review them in code review; avoid duplication.
- "The comments I've seen are useless." Then write better ones.

**Kinds of comments:**
- **Interface** (on classes, methods, variables): what the caller needs. Behaviour, arguments, return values, side effects, exceptions, preconditions. Higher-level than the code.
- **Data structure members:** what the value means, units, valid ranges, null meaning, ownership.
- **Implementation** (inside methods): sparse. Explain *what* a block does at a higher level, and *why* for anything tricky. Not *how*.
- **Cross-module:** design decisions spanning modules. Put them in one central file (e.g., `designNotes`) and reference it from code.

**Precision vs intuition:** low-level comments add precision (exact meaning, units, inclusive/exclusive bounds); high-level comments add intuition (what this is for, the overall approach).

**Write comments first:** write the class interface comment, then method signatures and interface comments, then instance-variable comments, then the bodies. This makes comments a design tool: hard-to-write comments reveal bad abstractions early.

## Choosing names

- Create an image: a name should tell the reader what the thing is and what it isn't.
- Be precise. Generic names are fine only for tiny scopes, like loop indexes.
- Be consistent: the same name always means the same thing, and different things get different names.
- Avoid extra words that add nothing (`fileObject` → `file`).
- Hard-to-name means likely bad design.

## Consistency

Names, coding style, interfaces with multiple implementations, design patterns, invariants. Document conventions, enforce with tools, follow existing conventions when in Rome, and don't change existing conventions unless the new one is much better and you can apply it everywhere.

## Code should be obvious

Things that help: good names, consistency, judicious white space, comments. Things that hurt: event-driven programming without docs, generic containers, mismatched declared/allocated types, code that violates reader expectations (e.g., an app that keeps running after `main` returns without saying so).

## Modifying existing code

- Stay strategic: after each change, the code should look as if it was designed that way.
- Keep comments near the code they describe; update them in the same change.
- Comments belong in the code, not the commit log (the commit log isn't where future readers look).
- Avoid duplicating documentation; reference the one authoritative place.
- Check the diff for comment rot before committing.
- Higher-level comments are easier to keep up to date.

## Views on software trends (paraphrase)

- **OOP and inheritance:** interface inheritance gives leverage; implementation inheritance creates dependencies between parent and child, so prefer composition where practical.
- **Agile:** fine, but take increments that are abstractions, not just features. Don't defer design indefinitely.
- **Unit tests:** valuable, especially as a refactoring safety net.
- **TDD:** focuses attention on making tests pass, which is tactical; prefer designing an abstraction then testing it. Exception: fixing a bug (write the failing test first).
- **Design patterns:** good when they fit; the risk is forcing a pattern where a simpler approach would work.
- **Getters/setters:** shallow methods that expose internal state; avoid where possible.

## Designing for performance

- Develop intuition for what's expensive (network round trips, I/O, allocations, cache misses).
- Measure before changing; measure after.
- Find the critical path for the common case; design it to be simple and fast; remove special cases from it.
- Clean design and high performance are usually compatible: deep modules with few special cases tend to be faster.

## Deciding what matters (2nd edition, ch. 21)

- Look for what matters: things that, if wrong, cause big problems, or that many other parts depend on.
- Minimise what matters: good defaults, hide details so fewer things matter to callers.
- Emphasise what matters: prominent naming, placement, documentation, repetition in key spots.
- Mistakes: treating too many things as important (clutter), or failing to recognise what is.
