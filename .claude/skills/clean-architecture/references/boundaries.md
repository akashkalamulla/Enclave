# Boundaries, humble objects, packaging and details (paraphrased)

## Boundary anatomy

- A boundary separates software elements and restricts the dependencies across it. The cost of not drawing one early: coupling that's expensive to remove later. The cost of drawing one: interfaces, data structures, dependency management.
- **Crossing a boundary** at runtime is a function call from one side to the other with some data. In source, the dependency must point toward the higher-level side.
- **Kinds of boundary:** monolith (source-level, all in one executable; polymorphism makes the plugin structure work), deployment components (DLLs/jars/packages), local processes (communication via sockets/queues), services (strongest; network latency matters). Even in a monolith, discipline at source-level boundaries matters.
- **Data crossing boundaries**: simple data structures (DTOs, request/response models), shaped for the inner circle's convenience. Never pass ORM rows, HTTP request objects, or framework entities inward.

## The clean architecture (typical scenario)

1. Controller packages input into a request model and passes it through an input port (interface) to the use-case interactor.
2. Interactor executes the use case using entities, and calls data-access interfaces (gateways) owned by the use-case layer.
3. Interactor produces a response model and passes it to an output port (presenter interface).
4. Presenter turns the response model into a view model (strings, flags, formatted dates).
5. View (humble) renders the view model.

All dependencies point inward; the flow of control goes out and back in via interfaces.

## Humble Object pattern

Split behaviour that's hard to test (close to a boundary) from behaviour that's easy to test.
- **View / Presenter**: presenter formats everything; the view just moves data to the screen.
- **Database gateways**: interface in the use-case layer (testable with fakes); SQL implementation is humble.
- **Data mappers / ORMs**: belong in the database layer; they create data structures, not business objects.
- **Service listeners**: the receiving side translates incoming messages into simple data and passes it across the boundary.

Every architectural boundary tends to have a humble object on one side.

## Partial boundaries (when a full one costs too much)

1. **Skip the last step**: create the separate interfaces and data structures, but keep everything in one component. Most of the cost, but upgrading later is easy. Risk: degradation over time.
2. **One-dimensional boundary / Strategy**: a single interface the client uses, implemented by the service. It sets up the inversion but nothing stops back-door dependencies.
3. **Facade**: the client calls a facade that delegates to service classes. Cheapest; the client still depends transitively on all of them.

Decide per boundary: anticipate the need, weigh the cost, watch for when it starts to hurt, then upgrade.

## Layers and boundaries

Boundaries can be needed along several axes at once: language/UI (text vs voice), delivery mechanism, data persistence, game rules. A real system has many potential boundaries. Use partial ones where full ones aren't justified yet, and keep watching.

## The Main component

The ultimate detail: creates factories, strategies, globals; loads config; injects dependencies; hands off to policy. Think of it as a plugin that sets up the environment, and you can have different Mains for dev, test, production, tenants or regions.

## Services: great and small

- Services are a form of process/platform boundary. That doesn't automatically make them an architectural boundary.
- Two claimed benefits are partly myths: **decoupling** (services still couple through shared data and record formats) and **independent development and deployment** (cross-cutting features can require changes to all of them).
- **The kitty problem**: in a taxi-dispatch system split into functional services, adding "kitten delivery" touched every service. The fix is to design services internally as components with SOLID/OCP and plugin structure, so new features are added by new components.
- Architecture is defined by the boundaries *within* the system, wherever they're physically realised.

## The test boundary

- Tests are part of the system, in the outermost circle. Nothing depends on them.
- **Fragile tests problem**: tests coupled to GUI or DB structure break with every cosmetic change and slow development down.
- Design for testability: give tests a **testing API** that reaches the use cases directly, bypassing UI, DB and security, so tests depend only on business behaviour. Decouple test structure from production structure.

## Embedded / hardware

Separate software from firmware: a Hardware Abstraction Layer (HAL) between business logic and hardware, an OS Abstraction Layer (OSAL) between business logic and the OS. Test business logic off-target.

## Details

- **The database is a detail.** The data model matters; the storage technology is an implementation choice. Don't let table shapes drive the domain; don't pass rows around the system.
- **The web is a detail.** It's an I/O device. UI fashions swing between centralised and distributed; keep business rules out of it.
- **Frameworks are details.** The author/user relationship is asymmetric: you commit to the framework; it doesn't commit to you. Keep it at arm's length: don't derive business objects from framework base classes; wire it in from Main; wrap it behind your own interfaces where it touches policy.

## Packaging options ("the missing chapter")

| Style | Description | Pros | Cons |
|---|---|---|---|
| Package by layer | `web/`, `service/`, `repository/` | Simple start | Screams nothing about the domain; nothing stops web calling repository directly |
| Package by feature | `orders/`, `customers/` each with all layers | Domain visible; changes localised | Layers inside a feature still blur |
| Ports and adapters | `domain/` (inside) + `infrastructure/` (outside); domain defines ports | Strong dependency direction | More ceremony |
| Package by component | Each feature's business logic + persistence behind one public interface; web outside | Strong encapsulation via visibility; fewer public types | Needs language support (package-private, modules) |

Whatever you choose, **enforce it with the compiler/module system or architecture tests**. Making everything public removes all the benefit. The devil is in the implementation details.
