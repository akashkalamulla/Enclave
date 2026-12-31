# Strategic design (paraphrased)

## Maintaining model integrity

**Bounded Context.** The explicit scope within which a particular model is defined and applies: team ownership, code base, database schema. Inside, keep the model strictly consistent; outside, don't worry about it. Signs of trouble: duplicate concepts (two models for the same thing that must be kept in sync) and false cognates (one term, two meanings).

**Continuous Integration (within a context).** Merge code and model changes frequently; automated tests; constant use of the language in conversation. This keeps one context from splintering.

**Context Map.** Describe every bounded context in play, their names, and their points of contact (translation, shared parts). Map the territory as it exists, not as you wish it were. Keep it public to all teams.

### Relationship patterns

| Pattern | Use when | Watch out for |
|---|---|---|
| **Shared Kernel** | Two closely collaborating teams; a small part of the model genuinely shared | Changes need both teams' agreement and combined tests; keep it small |
| **Customer/Supplier Development Teams** | Downstream depends on upstream, and upstream is willing to prioritise downstream needs | Needs joint planning and automated acceptance tests owned by downstream, run by upstream |
| **Conformist** | Upstream won't cater to downstream, but its model is acceptable | You inherit upstream's model quality; simplest integration |
| **Anticorruption Layer** | Upstream model is poor, legacy, or very different | Translation costs effort but protects your model. Built from a facade (simplifies the external system), adapters (convert protocols), translators (convert concepts) |
| **Separate Ways** | Integration benefits are small compared with the cost | Duplicated features; revisit if needs change |
| **Open Host Service** | Many consumers need the same integration | Define a protocol as a set of services; extend it rather than building one-off translators |
| **Published Language** | Translation between models needs a common medium | Use a well-documented shared language (industry standard schema, versioned API spec) |

A modern addition, commonly used though not named in the original book: **Big Ball of Mud** for areas with no clear model, marked on the map and walled off with an ACL.

Choosing: consider team relationships (who controls whom), model quality upstream, the cost of translation, and the value of autonomy. Transform boundaries gradually.

## Distillation

**Core Domain.** Boil the model down to the part that's most valuable and specialised. Put the strongest developers there; make it the richest model; minimise other work's claims on it.

**Generic Subdomains.** Cohesive parts that are needed but not distinguishing (time zones, accounting basics, org charts). Options: off-the-shelf, published model, outsourced, or in-house minimal implementation. Don't let them absorb top talent.

**Domain Vision Statement.** A one-page description of the core domain and the value it brings; guides decisions about what belongs in the core.

**Highlighted Core.** Make the core visible: a short distillation document describing core elements and interactions, and/or flags marking core elements in the code and model.

**Cohesive Mechanisms.** Separate complex computational mechanisms (graph traversal, rule engines) into a lightweight framework with an intention-revealing interface, so the core expresses *what*, not *how*.

**Segregated Core.** Refactor the model so core concepts are separated from supporting ones, strengthening core cohesion and reducing its coupling.

**Abstract Core.** For large models, identify the most fundamental concepts and factor them into abstract classes/interfaces in their own module, with detailed implementations in subdomain modules.

Order of distillation: domain vision statement and highlighted core first (cheap), then segregated core, cohesive mechanisms and abstract core (refactoring work).

## Large-scale structure

Used when a system is too big to understand without a guiding concept. Apply only what you need, and let the structure evolve (**Evolving Order**). Don't impose a rigid upfront framework.

- **System Metaphor**: a loose analogy that guides thinking (use with care; it can mislead).
- **Responsibility Layers**: organise the model into broad conceptual layers of responsibility, with dependencies only downward. Common layers in enterprise systems: *Potential* (what can be done, resources), *Operations* (what is being done), *Decision Support* (what should be done), *Policy* (rules and goals), *Commitment* (what we've promised).
- **Knowledge Level**: a group of objects that describe how another group should behave (configuration of rules/types as data), when the model needs to be configurable by users.
- **Pluggable Component Framework**: an abstract core of interfaces plus a framework that lets different implementations plug in. Useful for mature domains with several implementations.

## Bringing the strategy together

- Combine large-scale structure with bounded contexts (structure can span contexts or live inside one) and with distillation (structure helps reveal the core).
- Strategy should emerge from application development, not be imposed by an isolated architecture team. If an architecture team exists, it should be customer-focused and hands-on.
- Principles for strategic decisions: decisions must reach the entire team; the decision process must absorb feedback; the plan must allow for evolution; architecture teams shouldn't take the best people away from the core; strategic design needs minimalism and humility; objects are specialists while developers are generalists.

## Practical modern notes (beyond the original book)

- **Event Storming**, **Domain Storytelling** and **Example Mapping** are popular workshop techniques for knowledge crunching and finding context boundaries.
- **Domain events** are now a standard tactical building block for cross-aggregate and cross-context integration.
- **Microservices**: a service boundary works best when it matches a bounded context; splitting a context across services creates distributed coupling.
