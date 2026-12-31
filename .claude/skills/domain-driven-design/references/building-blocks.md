# Tactical building blocks (paraphrased)

## Knowledge crunching and language
- Developers and domain experts explore the domain together with concrete scenarios, sketch models, try them in code, and discard what doesn't work. Continuous learning; the model is a distillation, not a data dump.
- **Ubiquitous language**: one language across speech, diagrams, docs and code within a bounded context. Changes to the language are changes to the model. Experts should object when the language is awkward; developers should object when it's ambiguous.
- Documents and diagrams supplement conversation and code; keep them small and current. The code is the authoritative model.
- **Model-driven design**: the code mirrors the model closely enough that changing one means changing the other. **Hands-on modelers**: the people who model also write code, or the model degrades.

## Isolating the domain
- **Layered architecture**: UI (presentation), application (coordinates tasks, no business rules or state about the business), domain (concepts, rules, state), infrastructure (persistence, messaging, technical support). Each layer depends only downward; upward communication via callbacks/observers.
- **Smart UI (anti-pattern, sometimes the right call)**: all logic in the UI, talking straight to a shared DB. Fine for simple apps with unsophisticated teams; you can't evolve it into DDD without a rewrite, so choose consciously.

## Associations
- Impose a traversal direction; add qualifiers to reduce multiplicity; eliminate non-essential associations. Fewer, simpler associations make the model easier to implement and understand.

## Entities (reference objects)
- Defined by identity that runs through time and different representations, not by attributes.
- Strip the class down to identity and the behaviour essential to it; move attribute clusters into value objects.
- Define what makes identity: natural key, generated ID, or a combination. Make equality based on identity.

## Value Objects
- Describe a characteristic; no identity. Immutable; replace rather than modify.
- Can be freely shared and copied; simpler to test and reason about.
- Group related attributes into a whole (Address, Money with currency, DateRange with its rules).
- Associations between values: avoid bidirectional ones.

## Services
- For operations that are significant domain concepts but don't belong to an entity or value.
- Stateless; interface defined in the ubiquitous language; parameters and results are domain objects.
- Distinguish domain services (business meaning), application services (coordination, transactions, security) and infrastructure services (email, messaging).
- Overuse leads to anemic models. Try to place behaviour on entities and values first.

## Modules (packages)
- Tell the story of the system at a high level; named from the language; low coupling between, high cohesion within.
- Refactor modules as the model evolves. Don't let technical layering (all repositories in one package) override conceptual grouping.

## Aggregates
- A cluster of objects treated as a unit for data changes, with a **root** entity and a **boundary**.
- Rules: root has global identity; inner entities have local identity; nothing outside holds references to inner objects except transiently; only roots are obtained directly from repositories; inner objects may hold references to other roots; delete removes everything inside; all invariants hold when any change commits.
- Practical guidance: design small aggregates; reference other aggregates by identity; within one transaction change one aggregate; use eventual consistency across aggregates.

## Factories
- Encapsulate complex creation (and reconstitution from storage) so clients don't need to know internals.
- Each creation is atomic and enforces invariants. Can be a factory method on the root, a standalone factory, or a builder.
- Reconstitution factories don't assign new IDs and handle invariant violations in stored data deliberately.

## Repositories
- One per aggregate type, giving the illusion of an in-memory collection of roots: add, remove, get by ID, query by criteria/specification.
- Hide all storage technology. Keep transaction control with the client (application service), not inside the repository.
- Queries that return summary values or projections are fine. Don't let generic query APIs leak the storage model.

## Making implicit concepts explicit
- Listen to the language: terms experts use that don't exist in code; awkward phrases developers use.
- Scrutinise awkward code: long conditionals, special cases, procedures that feel like they encode a rule.
- Contemplate contradictions between experts; read domain literature; try, try again.
- Explicit **constraints** (a method or object that names and checks a rule), **processes** (services or strategies), and **specifications**.

## Specification
- A predicate object, `isSatisfiedBy(candidate)`, that states a business rule declaratively.
- Uses: **validation** (does this object meet the rule?), **selection/querying** (find all that meet it; translate to SQL in the repository), **building to order** (generate an object that meets it).
- Composable with and/or/not; can support subsumption checks.

## Supple design
- **Intention-revealing interfaces**: names state effect and purpose, not mechanism; callers shouldn't need to read the implementation.
- **Side-effect-free functions**: put as much logic as possible into functions that return results without changing state; keep commands (which modify) simple; move complex logic into value objects.
- **Assertions**: state post-conditions and invariants explicitly (in tests or code) so effects of operations are clear without tracing.
- **Conceptual contours**: decompose along the domain's natural divisions, where change happens together. Repeated refactoring reveals them.
- **Standalone classes**: minimise dependencies; a class understandable on its own is a big win.
- **Closure of operations**: operations whose argument and return types are the same as the implementer (e.g., Money + Money → Money). Simple to compose, no new concepts.
- **Declarative design / domain-specific languages**: express rules as composable declarations where it pays off.
- Angles of attack: carve off subdomains; draw on established formalisms (math, accounting) where they fit.

## Analysis and design patterns in the model
- Analysis patterns (e.g., accounting entries and postings) give a head start; adapt them to the domain's language.
- Design patterns become domain patterns when they carry domain meaning: **Strategy/Policy** for interchangeable business rules; **Composite** for part–whole domain structures.

## Refactoring toward deeper insight
- Beyond code-smell refactoring, the model itself is refactored as understanding deepens. Occasionally a **breakthrough** produces a much simpler, more powerful model: be ready to seize it, which requires tests and a clean codebase.
