---
name: refactoring-code-smells
description: Use when code needs restructuring without changing behaviour, when spotting code smells (duplicated code, long function, long parameter list, feature envy, shotgun surgery, divergent change, primitive obsession, repeated switches, data clumps, message chains, middle man, large class, refused bequest), before adding a feature to awkward code, or when asked to "refactor", "clean this up safely", "untangle this", or "which refactoring applies here". Based on Martin Fowler's Refactoring (2nd ed.).
---

# Refactoring lens (Martin Fowler, *Refactoring*, 2nd ed.)

## Core idea

Refactoring means changing the structure of code without changing what it does, in steps so small that the program keeps working after each one. Large restructurings are long chains of these safe steps. It pays off when it makes the next change cheaper, so it's done continuously as part of feature work. It isn't a separate project.

Three working rules:
- **Two hats.** At any moment you're either adding behaviour or refactoring, never both. Switch hats deliberately and commit between them.
- **Self-testing code first.** Refactoring without fast, automated tests is guesswork. If tests are missing, write them first (characterization tests, see `legacy-code-change`).
- **Smells point, refactorings act.** A smell is a sign that something might be wrong. The catalogue gives named, mechanical moves to fix it.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Plan how to keep a new codebase easy to change, or prepare code before a feature | **Design** |
| Find smells in existing code | **Review** |
| Restructure code safely | **Fix** |

---

## Mode 1 — Design (before and during building)

Refactoring changes how you design: you don't need to guess the perfect design up front, but you do need the conditions that make later change cheap.

1. **Build self-testing code from day one.** Tests should run in seconds with one command, and every bug fix starts with a failing test. Test where the risk is: boundaries, error paths, complex logic. You don't need to test every getter.
2. **Prefer the simplest design that serves today's needs.** Skip hooks for imagined futures (Speculative Generality). With good tests and refactoring skill, adding flexibility later costs about as much as adding it now, and you'll know more then.
3. **Preparatory refactoring.** Before adding a feature, ask whether a refactoring would make it easy. If so, refactor first (hat 1), then add the feature (hat 2).
4. **Integrate continuously.** Long-lived feature branches make refactoring painful because renames and moves conflict. Merge to mainline at least daily; hide unfinished work behind feature flags.
5. **Make performance a separate step.** Write well-factored code, then profile and tune the hot spots the profiler actually shows. Clean code is easier to tune.
6. **Use the IDE's automated refactorings** (rename, extract, inline, move, change signature). They're faster and safer than hand edits.

---

## Mode 2 — Review (find smells)

### Procedure

1. **Get candidates.** For anything bigger than a few files run `python3 scripts/scan_hotspots.py <repo>`. It flags long functions, long parameter lists, deep nesting, duplicated blocks and (with git) frequently changed large files. In a git repo, also look for **co-change**: files that always change together point to Shotgun Surgery or Divergent Change.
   ```bash
   git log --since="6 months ago" --name-only --pretty=format:"--%h" | awk '/^--/{if(n)for(i in f)for(j in f)if(i<j)print i" <-> "j; delete f; n=0; next} NF{f[$0]=1; n++} END{if(n)for(i in f)for(j in f)if(i<j)print i" <-> "j}' | sort | uniq -c | sort -rn | head -20
   ```
2. **Read the code** with the smell list below. Full descriptions and the refactorings each one points to are in `references/smells.md`.
3. **Prioritise smells in code that is changing.** A smelly module nobody touches costs little; a smelly module touched every sprint costs a lot.
4. **Report** each smell with location, evidence, and the named refactoring sequence that would fix it.

### The 24 smells (quick reference)

| Smell | Quick signal | First refactorings to try |
|---|---|---|
| Mysterious Name | You can't tell what it does from its name | Change Function Declaration, Rename Variable/Field |
| Duplicated Code | Same or similar logic in several places | Extract Function, Slide Statements, Pull Up Method |
| Long Function | Needs comments or blank-line sections to explain | Extract Function, Replace Temp with Query, Decompose Conditional, Replace Function with Command |
| Long Parameter List | Many args, args that travel together | Introduce Parameter Object, Preserve Whole Object, Remove Flag Argument, Combine Functions into Class |
| Global Data | Mutable state anyone can change | Encapsulate Variable, then narrow its scope |
| Mutable Data | Updates in many places cause surprises | Encapsulate Variable, Split Variable, Separate Query from Modifier, Change Reference to Value |
| Divergent Change | One module changes for many unrelated reasons | Split Phase, Move Function, Extract Class |
| Shotgun Surgery | One change touches many modules | Move Function/Field, Combine Functions into Class/Transform, Inline Function/Class |
| Feature Envy | A function uses another module's data more than its own | Move Function (possibly after Extract Function) |
| Data Clumps | The same 3–4 fields appear together repeatedly | Extract Class, Introduce Parameter Object |
| Primitive Obsession | Strings/numbers standing in for money, ranges, codes | Replace Primitive with Object, Replace Type Code with Subclasses |
| Repeated Switches | Same switch/if-cascade on a type in several places | Replace Conditional with Polymorphism |
| Loops | Imperative loops hiding filter/map/reduce intent | Replace Loop with Pipeline |
| Lazy Element | Class or function that adds nothing | Inline Function, Inline Class, Collapse Hierarchy |
| Speculative Generality | Hooks, params, abstract classes "for later" | Collapse Hierarchy, Inline, Change Function Declaration, Remove Dead Code |
| Temporary Field | Field set only in some circumstances | Extract Class, Move Function, Introduce Special Case |
| Message Chains | `a.b().c().d()` navigation | Hide Delegate, Extract Function + Move Function |
| Middle Man | Class that mostly delegates | Remove Middle Man, Inline Function |
| Insider Trading | Modules swapping private data | Move Function/Field, Hide Delegate, Replace Subclass/Superclass with Delegate |
| Large Class | Too many fields/methods/lines | Extract Class, Extract Superclass, Replace Type Code with Subclasses |
| Alternative Classes with Different Interfaces | Interchangeable classes with different method names | Change Function Declaration, Move Function, Extract Superclass |
| Data Class | Fields and accessors only, behaviour lives elsewhere | Encapsulate Record, Remove Setting Method, Move Function into it |
| Refused Bequest | Subclass ignores or overrides away what it inherits | Push Down Method/Field, Replace Subclass/Superclass with Delegate |
| Comments | Comments explaining confusing code | Extract Function, Change Function Declaration, Introduce Assertion |

### Report format

```
### [HIGH] Shotgun Surgery: adding a payment method touches 7 files
- Where: payments/{stripe,paypal,router,validators,receipts,refunds,admin}.ts
- Smell: Shotgun Surgery (Refactoring ch.3)
- Evidence: last 3 payment-method PRs each edited the same 7 files (git co-change)
- Why it matters: each new method costs ~2 days and two of the last three introduced a missed-case bug
- Fix sequence: Combine Functions into Class (PaymentMethod) → Move Function for each per-method branch →
  Replace Conditional with Polymorphism for the switch in router.ts. Effort: M
```

---

## Mode 3 — Fix (refactor safely)

### The loop

1. **Check the safety net.** Run the tests and confirm they pass. If coverage of the target is thin, add tests first: exercise the behaviour through the public interface and pin current outputs, even odd ones.
2. **Pick one smell, then one refactoring.** Name it (from `references/catalog.md`) and follow its mechanics.
3. **Take the smallest step, run the tests, commit.** If a test fails, revert to the last green commit rather than debugging forward. Small steps make that cheap.
4. **Repeat** until the smell is gone or the change you needed has become easy. Then stop.
5. **Keep refactoring commits separate from behaviour changes.** Reviewers can then check structure-only commits quickly.

### Sequencing tips

- **Long function:** rename the temps → Extract Function for each commented block or loop → Replace Temp with Query → Decompose Conditional → if locals still tangle everything, Replace Function with Command, then extract inside the command.
- **Conditional cascades on type:** Extract Function for each leg → Replace Type Code with Subclasses (or a strategy map) → Replace Conditional with Polymorphism.
- **Data-and-behaviour scattered:** Encapsulate Record/Collection → Move Function toward the data → Extract Class around the cluster.
- **Big rename or signature change across a published API:** use the migration form of Change Function Declaration: add the new function, delegate the old one to it, migrate callers, mark the old one deprecated, delete it later.
- **Inheritance pain:** Replace Subclass with Delegate or Replace Superclass with Delegate. Prefer delegation when the "is-a" relationship is shaky.
- **Mixed phases** (parse + compute + render in one function): Split Phase with an intermediate data structure.

### Example: Split Phase + Extract Function (TypeScript)

```ts
// Before: parsing and pricing tangled
function priceOrder(raw: string, catalog: Catalog) {
  const [sku, qtyStr] = raw.split(",");
  const qty = parseInt(qtyStr, 10);
  const p = catalog.find(sku)!;
  const base = p.unitPrice * qty;
  const discount = Math.max(qty - p.discountThreshold, 0) * p.unitPrice * p.discountRate;
  return base - discount;
}

// After: phase 1 parses, phase 2 prices. Each phase is testable on its own
function priceOrder(raw: string, catalog: Catalog): number {
  return priceLine(parseOrderLine(raw), catalog);
}
function parseOrderLine(raw: string): OrderLine {
  const [sku, qty] = raw.split(",");
  return { sku, quantity: parseInt(qty, 10) };
}
function priceLine(line: OrderLine, catalog: Catalog): number {
  const product = catalog.find(line.sku)!;
  return basePrice(line, product) - volumeDiscount(line, product);
}
```
Each arrow in the sequence is a separate green-test commit: Extract Function (the parse lines) → introduce the `OrderLine` type → Extract Function (pricing) → Extract Function (`basePrice`, `volumeDiscount`).

---

## When not to refactor

- The code works, nobody needs to change it, and you don't need to understand it: leave it.
- Rewriting is cheaper than refactoring. That's rare, and only works when you can verify the rewrite against the old behaviour.
- In the middle of a production incident: patch first, refactor in a calm follow-up.
- To make code "prettier" by someone's taste, with no change becoming easier. Refactoring is justified by economics: faster future change.

## Reference files

- `references/smells.md` — each smell: what it is, why it hurts, how to confirm it, which refactorings fix it.
- `references/catalog.md` — the refactorings, grouped as in the book (basic, encapsulation, moving features, organising data, conditionals, APIs, inheritance): when to use each, its mechanics in brief, and its inverse.
- `scripts/scan_hotspots.py` — candidate finder (long functions, params, nesting, duplicates, churn hotspots).
