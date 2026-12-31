---
name: domain-driven-design
description: Use when modelling a business domain in code, designing entities, value objects, aggregates, repositories, domain services or domain events, splitting a large system into bounded contexts or microservices, integrating with legacy or third-party systems, naming things after business concepts, or when domain logic is scattered, anemic, or inconsistent. Triggers include "DDD", "ubiquitous language", "aggregate boundaries", "bounded context", "context map", "anti-corruption layer", "core domain". Based on Eric Evans' Domain-Driven Design.
---

# Domain-Driven Design lens (Eric Evans, *Domain-Driven Design*)

## Core idea

For most business software, the hard part is the domain, not the technology. DDD puts a **model of the domain** at the centre: a deliberately simplified, shared understanding of how the business works, built by developers and domain experts together through **knowledge crunching**. That model is expressed in a **ubiquitous language** used in conversation, documents *and* code, and the code is bound tightly to it (**model-driven design**). When the code and the language drift apart, the model is broken.

Two levels:
- **Tactical** (inside one model): entities, value objects, aggregates, services, repositories, factories, modules, supple design.
- **Strategic** (across models and teams): bounded contexts, context maps, distillation of the core domain, large-scale structure.

DDD earns its cost when the domain is complex and is central to the business. For a simple CRUD app, a **Smart UI** or a thin transaction script can be the right choice. Say so explicitly when it applies.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Model a new domain, plan services, define contexts | **Design** |
| Assess an existing domain model or service split | **Review** |
| Reshape the model or integration | **Fix** |

---

## Mode 1 — Design

### Strategic first (the big picture)

1. **Find the core domain.** What part of the system gives the business its edge? That's where the best people and the richest model go. Classify the rest as **generic subdomains** (needed but not differentiating: identity, billing, notifications; buy or use off-the-shelf where possible) and supporting parts. Write a one-page **domain vision statement** for the core.
2. **Draw bounded contexts.** A bounded context is the explicit boundary within which one model and one language apply. The same word ("Customer", "Order", "Policy") can and should mean different things in different contexts. Signs you need a boundary: the same term carries conflicting meanings, different teams, different rates of change, different consistency needs.
3. **Map the relationships (context map).** For each pair of contexts that integrate, choose the pattern deliberately:
   - **Shared Kernel**: two teams share a small, jointly owned subset of the model.
   - **Customer/Supplier**: upstream plans around downstream's needs; downstream's acceptance tests run in upstream's CI.
   - **Conformist**: downstream adopts the upstream model as-is (when upstream won't accommodate you and the model is acceptable).
   - **Anticorruption Layer (ACL)**: downstream translates the upstream model into its own, isolating itself (facade + adapters + translators). The default for legacy or messy external systems.
   - **Open Host Service + Published Language**: upstream offers a well-documented protocol/format for many consumers.
   - **Separate Ways**: no integration; duplicate a little rather than couple.
4. **Map contexts to teams and deployables.** A service boundary should usually follow a bounded context, never cut through an aggregate.

### Tactical (inside a context)

5. **Build the ubiquitous language.** Run modelling conversations with domain experts using concrete scenarios. Keep a glossary. Every class, method and module name should come from it. If you'd have to translate when explaining the code to an expert, rename.
6. **Isolate the domain** with a layered architecture: UI → application (thin coordination, transactions, no business rules) → domain (all business rules) → infrastructure. Domain objects don't know about persistence or UI.
7. **Classify each concept:**
   - **Entity**: defined by identity and continuity over time (Customer, Shipment). Keep it focused on identity and the behaviour essential to it.
   - **Value Object**: defined only by its attributes; immutable, replaceable, comparable by value (Money, Address, DateRange). Prefer value objects; they're simpler and safer.
   - **Domain Service**: a significant domain operation that doesn't naturally belong to any entity or value (FundsTransfer). Stateless, named in the language.
   - **Domain Event** (common modern addition, not in the original book): something meaningful that happened (OrderPlaced), useful for integration between aggregates and contexts.
8. **Design aggregates.** Group entities and values that must be consistent together, under one **root**:
   - outside objects hold references only to the root;
   - every change goes through the root, which enforces the invariants;
   - one transaction modifies one aggregate (other aggregates are updated eventually, via events or application services);
   - keep aggregates small; reference other aggregates by ID;
   - deleting the root removes everything inside.
9. **Repositories** for aggregate roots only. They give the illusion of an in-memory collection (`add`, `get(id)`, query by intention/specification) and hide the storage. **Factories** for complex creation that must produce a valid aggregate atomically.
10. **Associations**: keep them minimal. Choose a single traversal direction, add qualifiers that reduce multiplicity, and drop associations that aren't essential.
11. **Modules** named from the language, grouping concepts that belong together, not by technical type.

**Design output:** core / generic / supporting split; context map (contexts, relationships, integration pattern for each); glossary; for the core context: aggregates (root, contents, invariants), entities, value objects, services, repositories, key domain events.

---

## Mode 2 — Review

| Look for | Signal | Usually means |
|---|---|---|
| Language drift | Code says `Item`/`Record`/`Data`; experts say "Policy", "Claim", "Shipment leg" | Model not bound to language; rename and re-model |
| Anemic domain model | Entities are getters/setters; rules live in services, controllers, SQL | Model-driven design lost; move behaviour into the model |
| Primitive obsession in domain | Money as float, IDs as raw strings, status as magic strings | Missing value objects |
| Bloated aggregates | Root loads huge object graphs; lock contention; slow writes | Aggregate boundary too wide; reference by ID |
| Cross-aggregate transactions | One transaction updates several aggregates | Boundaries wrong or invariants mis-assigned; use eventual consistency |
| Repositories for every table | DAO per entity/child, child objects saved directly | Aggregates not enforced |
| Invariants enforced outside the root | Validation spread across services and UI | Root not guarding consistency |
| One "Customer"/"Product" model for all teams | Fields used only by some teams; endless debates over meaning | Missing bounded contexts |
| Legacy/third-party model leaking in | Upstream field names and codes appear throughout your domain | Missing anticorruption layer |
| Shared database between services | Several services write the same tables | Contexts not separated; shared kernel by accident |
| Implicit concepts | Long conditionals encoding a rule nobody named; awkward code experts describe as one thing | Make the concept explicit (Specification, Policy, value object) |
| Technical module names | `models/`, `services/`, `utils/` dominate | Modules don't tell the domain story |
| Domain depends on infrastructure | Entities import ORM sessions, HTTP clients | Domain not isolated |

**Review output:** findings in the usual format (where, evidence, principle, impact, fix), plus a short assessment: is DDD even warranted here, and where is the core domain?

---

## Mode 3 — Fix

1. **Rename to the language** first: cheap, and it shows where the model is wrong.
2. **Extract value objects** from primitives and data clumps (Money, Quantity, EmailAddress, DateRange). Make them immutable with validation in the constructor.
3. **Move behaviour into the model.** Pull rules out of services/controllers into entities and values (Feature Envy cure). Application services shrink to: load aggregate → call domain method → save → publish events.
4. **Reshape aggregates.** Identify true invariants; shrink boundaries; replace object references between aggregates with IDs; route all mutation through the root; introduce domain events for cross-aggregate reactions.
5. **Make implicit concepts explicit**: a rule hidden in conditionals becomes a **Specification** (`isSatisfiedBy(candidate)`, usable for validation, selection and building to order) or a **Policy/Strategy** object; a process becomes a domain service.
6. **Introduce an anticorruption layer** around legacy/external systems: a facade over the external interface, adapters for each service, and translators that map external concepts to your model. Nothing outside the ACL sees the external model.
7. **Split contexts** when one model serves conflicting needs: separate the models, give each its own language and persistence, and integrate via a published language or events. Do it incrementally (strangler approach).
8. **Supple design** for the core: intention-revealing interfaces, side-effect-free functions (put complex logic in value-returning operations), assertions/invariants stated in tests, conceptual contours (split along the domain's natural seams), standalone classes, closure of operations (operations on values return the same type).
9. **Refactor toward deeper insight.** Keep revising the model as understanding improves. Occasional breakthroughs reshape the model; budget for them in the core.

### Example: anemic → rich (TypeScript)

```ts
// Before: rule lives in a service; Order is a bag of data
if (order.status === "OPEN" && order.lines.length < 50) { order.lines.push(line); order.total += line.price * line.qty; }

// After: the aggregate root guards its invariants
class Order {
  private lines: OrderLine[] = [];
  addLine(product: ProductId, qty: Quantity, price: Money): void {
    if (this.status !== OrderStatus.Open) throw new OrderClosed(this.id);
    if (this.lines.length >= Order.MAX_LINES) throw new TooManyLines(this.id);
    this.lines.push(new OrderLine(product, qty, price));
  }
  total(): Money { return this.lines.reduce((sum, l) => sum.plus(l.subtotal()), Money.zero(this.currency)); }
}
```

## Reference files

- `references/building-blocks.md` — tactical patterns in detail: layered architecture, Smart UI, associations, entities, value objects, services, modules, aggregates, factories, repositories, specification, supple design patterns, making implicit concepts explicit.
- `references/strategic-design.md` — bounded contexts, context map patterns (with when-to-use), distillation (core, generic subdomains, vision statement, highlighted/segregated/abstract core, cohesive mechanisms), large-scale structure (system metaphor, responsibility layers, knowledge level, pluggable component framework), and how to set strategy.
