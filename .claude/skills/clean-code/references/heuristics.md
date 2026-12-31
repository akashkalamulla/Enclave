# Clean Code heuristics catalogue

The IDs follow the book's Chapter 17 grouping (C = comments, E = environment, F = functions, G = general, J = Java, N = names, T = tests), so you can cite them in findings. Every explanation and fix below is a paraphrase, not the book's wording.

## Contents
- Comments (C1–C5) and good vs bad comment types
- Environment (E1–E2)
- Functions (F1–F4) and function rules
- General (G1–G36)
- Java-specific (J1–J3)
- Names (N1–N7) and naming rules
- Tests (T1–T9), F.I.R.S.T., TDD laws
- Objects, data structures and the Law of Demeter
- Error handling rules
- Concurrency rules

---

## Comments

| ID | Smell | What it looks like | Fix |
|---|---|---|---|
| C1 | Inappropriate information | Change history, author tags, ticket chatter inside source | Move to VCS / tracker; delete |
| C2 | Obsolete comment | Comment no longer matches code | Update or delete immediately |
| C3 | Redundant comment | `i++ // increment i`; Javadoc that repeats the signature | Delete |
| C4 | Poorly written comment | Rambling, ungrammatical, vague | Rewrite briefly and precisely, or delete |
| C5 | Commented-out code | Blocks of dead code kept "just in case" | Delete; VCS has it |

**Comments worth keeping:** legal headers where required; explanation of intent or a non-obvious decision; clarification of an obscure third-party return value you can't change; a warning of consequences ("this test takes 10 minutes"); TODOs that are tracked; amplification of something that looks unimportant but isn't; public API documentation.

**Comments to remove:** mumbling, redundant, misleading, mandated boilerplate on every function, journal entries, noise ("default constructor"), position markers/banners, closing-brace labels (they signal the function is too long), attributions, commented-out code, HTML in comments, non-local information (describing some other part of the system), too much information (RFC history), comments that need their own explanation.

First choice for a "what" comment: extract a function or variable whose name says it.

## Environment

| ID | Smell | Fix |
|---|---|---|
| E1 | Build takes more than one step | One command checks out and builds everything |
| E2 | Tests take more than one step | One command (or one IDE click) runs all tests |

## Functions

| ID | Smell | Fix |
|---|---|---|
| F1 | Too many arguments | 0–2 is good, 3 needs justification; group related args into an object |
| F2 | Output arguments | Return the result, or make the function a method of the mutated object |
| F3 | Flag (boolean) arguments | The function does two things; split into two named functions |
| F4 | Dead function | Delete functions nobody calls |

**Function rules:** small; does one thing (if you can extract another function with a name that isn't a restatement, it did more than one thing); one level of abstraction per function; stepdown order (each function followed by those it calls); hide a type switch once, inside a factory, and use polymorphism elsewhere; descriptive names, even long ones; no hidden side effects; command–query separation; prefer exceptions to returned error codes; extract try/catch bodies into their own functions (error handling is one thing); don't repeat yourself.

## General

| ID | Smell | Signal | Fix |
|---|---|---|---|
| G1 | Multiple languages in one file | HTML + SQL + JS + server code in one file | Separate files/templates per language |
| G2 | Obvious behaviour unimplemented | A function doesn't do what its name leads a reader to expect | Implement the expected behaviour or rename |
| G3 | Incorrect behaviour at boundaries | Off-by-one, empty input, max values untested | Test every boundary; don't trust intuition |
| G4 | Overridden safeties | Disabled warnings, skipped failing tests, ignored compiler errors | Turn the safeties back on, fix the cause |
| G5 | Duplication | Copy-paste, repeated if/switch chains, similar algorithms | Extract function/class; polymorphism; Template Method/Strategy |
| G6 | Code at wrong abstraction level | Base class/interface contains detail-level concepts | Move high-level concepts up, details down into implementations |
| G7 | Base class depends on derivatives | Parent references child types | Invert: parents know nothing of children |
| G8 | Too much information | Wide interfaces, many public fields/methods | Hide data, utilities, constants; keep interfaces small |
| G9 | Dead code | Unreachable branches, unused catch, unused params | Delete |
| G10 | Vertical separation | Variable declared far from use; private function far from caller | Move declarations and helpers next to their use |
| G11 | Inconsistency | Same thing done two different ways | Pick one convention and apply everywhere |
| G12 | Clutter | Unused variables, empty constructors, meaningless comments | Delete |
| G13 | Artificial coupling | Things placed together for convenience (general enum inside a specific class) | Move to where they belong |
| G14 | Feature envy | Method uses another object's data more than its own | Move the method to that object |
| G15 | Selector arguments | Boolean/enum/int argument choosing behaviour | Split into separate functions |
| G16 | Obscured intent | Dense expressions, Hungarian notation, magic numbers | Explanatory variables and names |
| G17 | Misplaced responsibility | Code placed where it's convenient, not where readers look for it | Put it where the reader expects it |
| G18 | Inappropriate static | Static function that might need polymorphic behaviour | Make it an instance method |
| G19 | Missing explanatory variables | Long calculations inline | Break into named intermediate variables |
| G20 | Function name doesn't say what it does | `date.add(5)` — days? weeks? mutates? | Rename (`addDaysTo`, `daysLater`) |
| G21 | Don't understand the algorithm | Code that passes tests by fiddling | Refactor until the logic is obviously correct |
| G22 | Logical dependency not physical | Module assumes a constant/behaviour of another without asking | Make the dependency explicit (ask the owner) |
| G23 | If/else or switch where polymorphism fits | Repeated type-switching | Polymorphism (one switch allowed for construction) |
| G24 | Ignoring standard conventions | Team style not followed | Follow the team/language standard |
| G25 | Magic numbers | Raw literals with meaning | Named constants |
| G26 | Imprecision | Float for money, ignoring concurrency, lazy assumptions | Be precise about types, nulls, races, edge cases |
| G27 | Convention instead of structure | Naming conventions enforcing design rules | Enforce with structure (abstract methods, types) |
| G28 | Unencapsulated conditionals | `if (timer.hasExpired() && !timer.isRecurrent())` | `if (shouldBeDeleted(timer))` |
| G29 | Negative conditionals | `if (!buffer.shouldNotCompact())` | Express positively |
| G30 | Function does more than one thing | Sections separated by blank lines or comments | Extract each section |
| G31 | Hidden temporal coupling | Calls must happen in an order nothing enforces | Make each step take the previous step's result as input |
| G32 | Arbitrary structure | Structure without reason | Structure that communicates intent |
| G33 | Unencapsulated boundary conditions | `+1`/`-1` scattered around | Name the boundary once (`nextLevel = level + 1`) |
| G34 | Function mixes abstraction levels | High-level policy next to low-level detail | Each function one level below its name |
| G35 | Configurable data buried low | Default values or constants deep in the call tree | Hoist to top-level config, pass down |
| G36 | Transitive navigation | `a.getB().getC()` | Ask direct collaborators only (Law of Demeter) |

## Java-specific (apply with care in other languages)

| ID | Advice | Modern note |
|---|---|---|
| J1 | Wildcard imports for long import lists | Dated: most style guides and linters now prefer explicit imports |
| J2 | Don't inherit constants (interface-constant trick) | Still valid: use static imports or a dedicated class |
| J3 | Enums over int constants | Still valid in every language with real enums |

## Names

| ID | Rule |
|---|---|
| N1 | Choose descriptive names; revisit them as understanding grows |
| N2 | Name at the right abstraction level (`Modem.connect`, not `Modem.dial` when not all modems dial) |
| N3 | Use standard nomenclature (pattern names, domain terms, project vocabulary) |
| N4 | Unambiguous names; prefer long and clear over short and vague |
| N5 | Name length matches scope: `i` in a 3-line loop, full words for wider scopes |
| N6 | No encodings (type prefixes, `m_`, Hungarian) |
| N7 | Names describe side effects (`createIfAbsent`, not `get`) |

Also: avoid disinformation (`accountList` that isn't a List); make meaningful distinctions (not `a1`, `a2`, `ProductInfo` vs `ProductData`); pronounceable; searchable; no mental mapping; one word per concept; no puns (same word for different meanings); solution-domain names for technical concepts, problem-domain names otherwise; add context with classes/prefixes only when needed.

## Tests

| ID | Rule |
|---|---|
| T1 | Insufficient tests: test everything that could break |
| T2 | Use a coverage tool to find gaps |
| T3 | Don't skip trivial tests; they're cheap documentation |
| T4 | An ignored test is a question about an ambiguous requirement; resolve it |
| T5 | Test boundary conditions |
| T6 | Bugs cluster; test exhaustively near a bug |
| T7 | Patterns in which tests fail point at the cause |
| T8 | Patterns in coverage (what isn't run) can reveal the bug |
| T9 | Tests must be fast or people stop running them |

**F.I.R.S.T.** Fast; Independent (no ordering dependencies); Repeatable (any environment, offline); Self-validating (boolean outcome); Timely (written just before the production code).

**Three laws of TDD (summary):** write no production code without a failing test; write only enough test to fail; write only enough code to pass. Keep tests as clean as production code; a dirty test suite eventually gets thrown away, and then the code rots. One concept per test; minimise asserts per concept; build-operate-check structure; a domain-specific testing API for readability.

## Objects, data structures, Law of Demeter

- An **object** hides its data and exposes operations. Adding new *types* is easy; adding new *operations* touches every type.
- A **data structure** exposes data with no meaningful behaviour. Adding new *operations* is easy; adding new *types* touches every function.
- Choose deliberately. Avoid **hybrids** (half object, half struct).
- **Law of Demeter:** a method should call methods only on its own object, its parameters, objects it creates, and its fields — not on objects returned by those calls. Chains through plain data structures are fine; chains through objects reveal their internals. Fix: tell the object to do the work (`ctxt.createScratchFileStream(name)` instead of navigating to a path).
- **DTOs/active records** are data structures; don't put business rules in them. Put rules in separate objects.

## Error handling

- Use exceptions (or result types), not error codes.
- Write the try/catch/finally first when code can fail; it defines the transaction scope.
- In languages with checked exceptions, prefer unchecked: checked exceptions break encapsulation up the call stack.
- Give each exception context: the operation that failed, the inputs, the cause.
- Define exception classes around how callers will handle them; wrap noisy third-party APIs so they throw one type.
- Special Case pattern: return an object that handles the special case (an empty list, a `NullCustomer` with zero spend) instead of making every caller check.
- Don't return null. Don't pass null.

## Concurrency

- Keep concurrency-related code separate (single responsibility).
- Limit the scope of shared data; prefer copies; make threads as independent as possible.
- Know the library: thread-safe collections, executors, futures, non-blocking structures.
- Know the classic models: producer–consumer, readers–writers, dining philosophers.
- Avoid depending on several methods of a shared object inside one critical section; if you must, use client-based locking, server-based locking or an adapted server.
- Keep synchronized sections small; think through shutdown early.
- Testing: treat spurious failures as real threading bugs; get non-threaded code working first; make threaded code pluggable and tunable; run with more threads than processors, on several platforms; instrument to force failures (jiggling).
