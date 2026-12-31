---
name: clean-architecture
description: Use when deciding how to structure an application or service (layers, packages, modules, boundaries), checking dependency direction, applying SOLID, separating business rules from frameworks/database/UI, breaking package cycles, choosing between monolith and services, or when asked "how should I organise this codebase?", "is our architecture clean?", "hexagonal / ports and adapters / onion", "my business logic is stuck in controllers or ORM models". Based on Robert C. Martin's Clean Architecture.
---

# Clean Architecture lens (Robert C. Martin, *Clean Architecture*)

## Core idea

The goal of architecture is to **minimise the human effort needed to build and maintain the system** over its life. Software has two values: its behaviour (what it does today) and its structure (how easy it is to change). Structure is the more important one, because a system that works but can't change soon stops working for its users. Good architecture keeps options open by treating **details** (database, web framework, UI, delivery mechanism, devices) as plugins to the **policy** (business rules).

The organising rule is the **Dependency Rule**: source-code dependencies point only inward, toward higher-level policy. Inner circles (entities, use cases) know nothing about outer circles (controllers, gateways, frameworks, DB, UI). Data that crosses a boundary does so as simple structures in the shape the inner circle needs.

```
 Frameworks & drivers (web, DB, UI, devices, external services)
   Interface adapters (controllers, presenters, gateways, repositories impls)
     Application business rules (use cases / interactors)
       Enterprise business rules (entities)
```

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Structure a new system, service or module | **Design** |
| Assess an existing codebase's structure | **Review** |
| Untangle dependencies, extract business rules | **Fix** |

---

## Mode 1 — Design

1. **Find the policy.** List the **entities** (critical business rules and data that would exist even without software, like loan interest calculation) and the **use cases** (application-specific rules: inputs, steps, outputs, e.g., "create loan"). These are the centre.
2. **Make the architecture scream the domain.** The top-level folder structure should say "health-care system" or "inventory system", not "Rails app" or "Spring app". Use cases should be visible as first-class units.
3. **Draw boundaries between what matters and what doesn't.** Business rules on one side; I/O, frameworks, DB on the other. At each boundary, the inner side owns an interface (input port, output port / gateway); the outer side implements it (DIP). The flow of control can cross outward while source dependencies still point inward.
4. **Defer details.** Choose the database, web framework and messaging as late as practical. Write the use cases against interfaces first; an in-memory implementation is often enough to start.
5. **Pick the boundary strength per boundary**, based on how likely the two sides are to change independently and how expensive full separation is:
   - full boundary (separate interfaces + data structures on both sides, possibly separately deployable);
   - **partial boundaries**: skip the last step (same component, separate interfaces), a one-dimensional strategy interface, or a facade. Cheaper; upgrade when needed.
   Don't build every boundary up front. Watch for the point where the missing one starts to hurt.
6. **Choose a packaging strategy**: package by layer (simple, weak), by feature (better), ports and adapters (domain inside, infrastructure outside), or **package by component** (business logic and persistence for one feature behind one public interface; the web layer outside). Use the language's access modifiers or module system to enforce the boundaries. Otherwise people will bypass them.
7. **Main is a plugin.** A `main`/composition root creates all the concrete objects, wires implementations to interfaces, and hands control to the high-level policy. It's the dirtiest component and the only one that knows everything.
8. **Plan for testing as part of the architecture.** Tests are the outermost circle. Give them a stable testing API into the use cases, so they don't break with every UI or schema change.
9. **Services are deployment choices, not architecture.** Splitting into services doesn't by itself decouple anything. A change that touches every service (the "kitty problem") reveals that the boundaries cut across the domain. Services can have internal clean architecture; boundaries between components matter more than process boundaries.

**Design output:** the entity and use-case list; a ring diagram or table placing each component; boundary interfaces (ports) with their owners; package layout; what's deferred; what's a partial boundary and when to make it full.

---

## Mode 2 — Review

### Procedure

1. **Map the dependencies.** Run:
   `python3 scripts/dep_graph.py <src-root> --depth 2 --rule "domain->web" --rule "domain->infrastructure"`
   (adjust package names to the codebase; each `--rule a->b` means a must not depend on b). It reports package cycles, rule violations, and stability metrics. `--dot deps.dot` produces a Graphviz graph.
2. **Run the scream test.** Read the top-level directory tree. Does it name use cases and domain concepts, or frameworks?
3. **Check where business rules live.** Grep for pricing/validation/eligibility logic in controllers, views, ORM models, SQL, message handlers. Business rules there are welded to the detail.
4. **Check the inward dependency.** Do entities or use cases import framework, ORM, HTTP, or SDK types? Do they return framework objects (HTTP responses, ORM rows)?
5. **Check SOLID** at class level and the **component principles** at package level (summary below, detail in `references/principles.md`).
6. **Check the test boundary.** Do tests reach through the GUI or DB for business rules? That makes them fragile.

### What to flag

| Finding | Principle |
|---|---|
| Domain/use-case code imports web, ORM, DB driver, or SDK | Dependency Rule / DIP |
| Package cycle | Acyclic Dependencies Principle (ADP) |
| Stable package depends on a volatile one | Stable Dependencies Principle (SDP) |
| Very stable package with no abstractions (zone of pain) | Stable Abstractions Principle (SAP) |
| Class with several reasons to change, serving different actors | Single Responsibility (SRP: one actor per module) |
| New behaviour requires editing a core module instead of adding code | Open–Closed (OCP) |
| Subtype breaks callers' expectations (special-casing `if type == …`) | Liskov Substitution (LSP) |
| Clients depend on fat interfaces/modules they barely use | Interface Segregation (ISP) |
| Business rules in controllers / ORM entities / SQL | Policy mixed with detail |
| ORM entities used as domain entities across all layers | Details leaking inward |
| Folder structure by framework, not by use case | Screaming Architecture |
| Hard-to-test presentation or DB logic mixed with testable logic | Humble Object missing |
| Duplicated code across use cases removed into one shared function that two actors pull in different directions | Accidental vs true duplication |
| "Microservices" that must all change for one feature | Services aren't the boundary; the kitty problem |

### Report format

```
### [HIGH] Domain depends on web layer (Dependency Rule)
- Where: app/domain/pricing.py:1 imports app/web/controller.py
- Evidence: dep_graph shows cycle app/domain ⇄ app/web
- Why it matters: pricing can't be tested or reused without the web framework; web changes break pricing
- Fix: move current_user lookup to the controller; pass the user (or a discount policy) into pricing.
  If pricing needs something from outside, define a port in domain and implement it in web. Effort: S
```

---

## Mode 3 — Fix

Work from the inside out, one boundary at a time, with tests:

1. **Extract business rules** from controllers/ORM models/handlers into plain use-case classes (interactors) and entities. The controller becomes: parse request → build request model → call use case → presenter formats response model.
2. **Invert outward dependencies.** Where a use case calls the DB, SDK or mailer, define an interface owned by the use-case layer (`OrderRepository`, `PaymentGateway`, `Notifier`) and implement it in the adapter layer.
3. **Break cycles**: apply DIP (introduce an interface in the depended-on direction), or extract the shared part into a new component both depend on.
4. **Separate domain models from persistence models** where the ORM's shape is distorting the domain. Map at the gateway. (For simple CRUD, using one model is fine; don't add ceremony without a reason.)
5. **Apply Humble Object** at hard-to-test boundaries: presenter (testable) vs view (humble); gateway interface (testable use case) vs DB implementation (humble).
6. **Introduce a composition root** (`main`): move wiring out of business classes.
7. **Enforce it** with tooling: module boundaries, access modifiers, import-linter/ArchUnit/dependency-cruiser rules in CI, so the structure doesn't erode again.

### Example (Python): use case behind ports

```python
# domain/use_cases/place_order.py — knows nothing about Flask, SQL or SMTP
class PlaceOrder:
    def __init__(self, orders: OrderRepository, prices: PriceCatalog, notifier: Notifier):
        self._orders, self._prices, self._notifier = orders, prices, notifier

    def execute(self, req: PlaceOrderRequest) -> PlaceOrderResponse:
        order = Order.create(req.customer_id, [(l.sku, l.qty, self._prices.price_of(l.sku)) for l in req.lines])
        self._orders.add(order)
        self._notifier.order_placed(order)
        return PlaceOrderResponse(order_id=order.id, total=order.total)

# adapters/web/orders_controller.py — the framework lives out here
@app.post("/orders")
def post_order():
    resp = container.place_order.execute(PlaceOrderRequest.from_json(request.json))
    return jsonify(OrderPresenter.present(resp)), 201
```
`OrderRepository`, `PriceCatalog` and `Notifier` are interfaces in the domain package; SQL, HTTP and email implementations live in adapters and are wired in `main`.

---

## Don't over-apply

- **Every boundary costs something.** For small apps, scripts, prototypes and CRUD over a database, a full four-ring architecture is overkill. Use partial boundaries and add more as change pressure shows up. Interfaces with one implementation that only forward calls are shallow modules (see `software-design-philosophy`).
- **Not all duplication is bad.** Two use cases with similar code serving different actors will drift apart. Merging them couples two actors (accidental duplication).
- **Clean architecture inside a service is still useful** when that service has real business logic; it isn't only for monoliths.

## Reference files

- `references/principles.md` — SOLID, component cohesion (REP/CCP/CRP), component coupling (ADP/SDP/SAP) with metrics, and the paradigms' contributions.
- `references/boundaries.md` — boundary anatomy, Humble Object, partial boundaries, policy and level, the four packaging styles, details (DB/web/frameworks), services and the test boundary.
- `scripts/dep_graph.py` — package dependency graph, cycles, rule violations, I/A/D metrics, Graphviz output.
