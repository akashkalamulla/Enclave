---
name: legacy-code-change
description: Use when changing code that has few or no tests, when a class "can't be put in a test harness", when a method is too big or tangled to test, when dependencies (singletons, statics, globals, database/network calls in constructors, huge libraries) block testing, when asked to add a feature or fix a bug safely in old code, or to write characterization tests. Also use when designing new code to be testable from the start. Based on Michael Feathers' Working Effectively with Legacy Code.
---

# Legacy code lens (Michael Feathers, *Working Effectively with Legacy Code*)

## Core idea

**Legacy code is code without tests.** Age and language don't matter. Without tests you can't tell whether a change made things better or worse, so every edit is "edit and pray". The goal is to move to **cover and modify**: put a small safety net around exactly the code you're about to change, then change it.

The catch: to add tests you often have to change code, and to change code safely you need tests. You break the loop with **minimal, careful, mostly mechanical changes** that break dependencies just enough to get the code under test. Those changes may look a little ugly at first; that's acceptable, and you clean them up once tests protect the code.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Design new code so it never becomes hard to test | **Design** |
| Assess how risky/testable existing code is | **Review** |
| Change, fix, or extend untested code safely | **Fix** |

---

## Mode 1 — Design (testable from day one)

Most "legacy" pain comes from a small set of construction habits. Avoid them in new code:

1. **Constructors do no real work.** They don't open connections, read files, start threads or call `new` on heavyweight collaborators. Pass collaborators in (parameterized constructor / dependency injection).
2. **No hidden global access.** Singletons, static registries, ambient config and the system clock reached from deep inside logic make code untestable. Pass them in, or put them behind an interface you can replace.
3. **Wrap third-party and platform APIs** behind thin interfaces you own, especially SDKs, frameworks, and anything that talks to the network, disk or time. Keep the wrapper thin and dumb; test your logic against a fake.
4. **Separate decisions from effects.** Keep calculation and policy in functions that take data and return data; push I/O to the edges.
5. **Keep a seam at every boundary.** A *seam* is a place where you can change behaviour without editing the code there. The *enabling point* is where you choose which behaviour runs. Interfaces plus constructor injection are the most useful seam in OO code; function parameters work in functional code.
6. **Write tests first or alongside**, for new code: write a failing test → make it compile → make it pass → remove duplication → repeat.

---

## Mode 2 — Review (testability and change-risk audit)

Look for the obstacles that will block the next change. For each class or module that changes often:

| Look for | Why it blocks testing |
|---|---|
| Constructor creates collaborators, opens connections, reads config | You can't build the object in a test |
| Calls to singletons / static methods / globals inside logic | You can't substitute behaviour |
| Parameters that are hard to create (huge objects, framework types) | Tests need monstrous setup |
| Methods hundreds of lines long ("monster methods") | You can't cover all paths or see effects |
| Classes with dozens of responsibilities | Every test drags in everything |
| Direct, scattered calls to a library/API (SQL, HTTP, SDK) across the code | No single place to fake it |
| Hidden side effects (writes to globals, statics, files) | You can't sense what a call did |
| No tests at all on code that changes weekly | Highest-risk area of the system |

**Prioritise** by how often the code changes times how hard it is to test. `python3 scripts/scan_hotspots.py <repo>` lists change hotspots (git churn × size), monster methods, deep nesting and long parameter lists. Code that never changes can stay as it is.

**Report format** — for each hotspot: location; obstacles found (with the dependency-breaking technique that would remove each); recommended first test (what to pin and how to sense it); estimated effort.

---

## Mode 3 — Fix (change untested code safely)

### The legacy code change algorithm

1. **Identify change points.** Where exactly must the code change? If you don't understand the code well enough, use the *understanding techniques* below first.
2. **Find test points.** Where can you detect the effect of the change? Trace effects forward from the change point (an **effect sketch**: what values, return values and outputs can this change affect?). Look for a **pinch point**, a narrow place where tests cover many changes at once.
3. **Break dependencies.** Do just enough to get the class into a harness and the method callable. Two reasons to break a dependency: **sensing** (you can't see what the code did) and **separation** (you can't even run it in a test). Choose from `references/dependency-breaking.md`. While there are no tests, do this conservatively:
   - **Preserve signatures**: copy and paste whole method signatures instead of retyping them.
   - **Lean on the compiler**: change a declaration and let the compile errors show you every place to update.
   - **Single-goal editing**: do one thing at a time.
   - Pair with someone if you can.
4. **Write characterization tests.** Pin what the code *does now*, not what it should do:
   - call the code in a test, assert something you know is wrong, let the failure tell you the actual value, then make that the expectation;
   - cover the paths your change touches, plus a few around them;
   - if you find a bug, note it and keep pinning current behaviour; fix it as a separate, deliberate change.
5. **Make the change and refactor**, test-first where possible, now that you're covered.

### When there's no time to get the class under test

Don't add new logic inline in a big untested method. Instead:

- **Sprout Method / Sprout Class.** Write the new behaviour as a new method (or new class, if the host class can't be instantiated in a test), fully tested, and call it from the old code with one line.
- **Wrap Method / Wrap Class.** Rename the old method, create a new method with the old name that calls the old one and adds the new behaviour before or after it. Wrap Class is the decorator version.

Both leave the old code untouched and the new code tested. They're temporary; come back to cover the old code.

### Understanding unfamiliar code

- **Scratch refactoring**: refactor freely to learn, then throw the changes away (`git stash`/`reset`).
- **Effect sketches and feature sketches**: draw which methods use which fields; clusters show hidden classes.
- **Listing markup**: print or annotate the method, mark responsibilities, bracket blocks, mark which variables each block changes.
- **Telling the story of the system**: explain the architecture in a few sentences to find what's essential.
- **Delete unused code.**

### Monster methods

- **Bulleted** (long sequence, little nesting) vs **snarled** (deeply nested). Snarled ones need more care.
- Prefer **automated refactoring tools** for extractions when there are no tests; they preserve behaviour mechanically.
- If no tool: add **sensing variables** (temporary fields that record which branch ran) so tests can see inside; **extract what you know** in small pieces, starting with low fan-in code; **gleaning dependencies**: test the important behaviour first and extract around it.
- **Break Out Method Object**: turn the monster into a class whose locals become fields; then extract methods freely inside it.
- Skeletonize (leave the control structure, extract the blocks) or find sequences (extract condition + action together).

### Too-big classes

Find responsibilities by grouping methods, looking at private methods that cluster, finding decisions that could change independently, drawing feature sketches of internal relationships, and stating the class's primary responsibility in one sentence (Single Responsibility). Use **Extract Class** only once tests cover what you move. If they don't, extract along the lines of the change you're making now and leave the rest for later.

### Duplicated changes

Remove duplication in small steps (extract the common pieces first, then unify). Each time a duplicated change comes up, merge one more copy.

### Feeling overwhelmed

Pick the next change, get it under test, and leave that area better covered. Each change makes the next one in that area cheaper. Don't plan a big rewrite; grow islands of tested code.

## Reference files

- `references/dependency-breaking.md` — the 24 dependency-breaking techniques: when to use each, steps in brief, risks, and a quick chooser by obstacle.
- `references/situations.md` — "I need to…" problems (can't instantiate the class, can't run the method, can't tell what to test, library dependencies, non-OO code, and others) mapped to approaches.
- `scripts/scan_hotspots.py` — finds churn hotspots, monster methods, deep nesting and duplication, so you know where tests pay off first.
