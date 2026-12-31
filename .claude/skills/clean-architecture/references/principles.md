# Principles (paraphrased summary)

## Programming paradigms: what each takes away

- **Structured programming** removes unrestrained jumps, which makes functions decomposable and testable (falsifiable) units.
- **Object-oriented programming**, architecturally, gives safe polymorphism. Its key benefit is **dependency inversion**: any source dependency can be pointed in whichever direction you need, enabling a plugin architecture.
- **Functional programming** limits assignment. Race conditions, deadlocks and concurrent-update bugs all need mutable variables, so segregate mutable state into a small, well-protected part and keep the rest immutable. Event sourcing takes this to storage: store transactions, derive state.

## SOLID (module level)

| Principle | Paraphrase | Violation signals | Typical fix |
|---|---|---|---|
| **SRP** Single Responsibility | A module should answer to one actor (one group of stakeholders) | One class used by accounting, HR and DBAs; merges from different teams collide | Split by actor; facade if callers want one entry point |
| **OCP** Open–Closed | Extend behaviour by adding code, not changing existing code; protect higher-level components from lower-level change | Every new type edits a switch in core code | Direct dependencies toward policy; polymorphism/strategy; plugins |
| **LSP** Liskov Substitution | Subtypes must be substitutable for their base types, including for services with the same interface (REST APIs too) | `if isinstance(x, Square)`; dispatch tables special-casing one vendor | Fix the abstraction; isolate the oddity in config or an adapter |
| **ISP** Interface Segregation | Don't depend on things you don't use | Clients recompile/redeploy for changes they don't care about; fat modules dragged in | Role interfaces per client group; avoid heavyweight dependencies |
| **DIP** Dependency Inversion | Source dependencies should refer to abstractions, not volatile concretions | `new ConcreteDb()` in business code; importing framework types in policy | Depend on stable interfaces; create concretions in factories/main; don't derive from or override volatile concretions |

DIP rule of thumb: depending on stable concrete things (the language's string type, standard library) is fine; depend abstractly on things that change.

## Component cohesion (what goes in a component)

| Principle | Paraphrase | Pulls toward |
|---|---|---|
| **REP** Reuse/Release Equivalence | The unit of reuse is the unit of release: version it, release it together, its classes should form a cohesive group | Grouping for reusers |
| **CCP** Common Closure | Gather things that change for the same reasons at the same times; separate things that change for different reasons (SRP for components) | Larger components, fewer releases for one change |
| **CRP** Common Reuse | Don't force users to depend on things they don't need; classes used together belong together (ISP for components) | Smaller components |

These pull against each other (a tension triangle). Early in a project, favour CCP (developability); as the project matures and others reuse it, shift toward REP/CRP.

## Component coupling (relationships between components)

**ADP: Acyclic Dependencies.** No cycles in the component dependency graph. Cycles make components effectively one big component: you can't release, build or test them independently. Break a cycle by (a) applying DIP (put an interface where the dependency should be reversed), or (b) creating a new component both depend on.

**SDP: Stable Dependencies.** Depend in the direction of stability. Measure:
- Fan-in: classes outside depending on classes inside.
- Fan-out: classes inside depending on classes outside.
- **Instability I = Fan-out / (Fan-in + Fan-out)**, 0 = maximally stable, 1 = maximally unstable.
A component's I should be greater than the I of the components it depends on. Volatile components (UI, features expected to change) should be unstable (high I).

**SAP: Stable Abstractions.** A component's abstractness should match its stability. **Abstractness A = abstract classes and interfaces / total classes.** Stable components (low I) should be abstract (high A) so they can be extended without modification.

**Main sequence:** the line A + I = 1. **Distance D = |A + I − 1|**, ideally near 0.
- **Zone of pain** (I≈0, A≈0): stable and concrete. Hard to change because many depend on it, hard to extend because nothing's abstract. A database schema is the classic example. Acceptable for non-volatile things (standard library, string utilities).
- **Zone of uselessness** (I≈1, A≈1): abstract, but nobody depends on it. Usually dead abstractions.

Track D over releases. Packages drifting away from the main sequence deserve a look.

## Architecture-level principles

- **Keep options open**: defer decisions about details. Good architects maximise the number of decisions not made.
- **Independence**: support use cases (visible in the structure), operation (scale, throughput), development (teams work independently), deployment (deploy without heroics).
- **Decoupling layers** (UI, application-specific rules, application-independent rules, DB) and **decoupling use cases** (vertical slices).
- **Decoupling modes**: source level (same process, separate modules), deployment level (separate jars/DLLs/libraries), service level (separate processes/network). Start at source level and move outward only when needed. Being able to move between modes is the real goal.
- **True vs accidental duplication**: if two pieces change for different reasons at different rates, they aren't really duplicates. Don't unify them.
- **Policy and level**: level = distance from inputs and outputs. Higher-level policies (far from I/O) change less often and for more important reasons; lower-level policies should depend on them, not the other way round.
