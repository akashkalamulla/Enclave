# Design doc template

Fill each section in proportion to the project's size and risk. Delete sections that don't apply, and say why in one line. The lens in brackets is the skill to consult.

---

# <System name>: technical design

**Status:** draft / reviewed / approved · **Owner:** · **Date:**

## 1. Problem and goals
- Who are the users and what jobs do they need done?
- Business value and success metrics.
- Non-goals.
- Constraints: deadline, team size and skills, compliance, budget, existing systems.

## 2. Domain model [domain-driven-design]
- **Core domain** (where we differentiate) vs **generic/supporting subdomains** (buy, reuse, keep simple).
- **Glossary** (ubiquitous language): term → meaning in this context.
- **Bounded contexts and context map:** each context, its owner, and its relationship to the others (shared kernel, customer/supplier, conformist, anticorruption layer, open host/published language, separate ways).
- **Core aggregates:** root, contents, invariants, domain events emitted.
- Is full DDD justified here? (yes/no and why)

## 3. Use cases and architecture [clean-architecture]
- Use cases (actor → goal → main flow → key failure cases).
- Component diagram: entities, use cases, adapters, frameworks/drivers; dependency direction.
- Ports (interfaces owned by the inside) for each external dependency, and their adapters.
- Packaging style and how it's enforced (module boundaries, architecture tests).
- Deferred decisions (and the date or trigger for deciding).
- Deployment units: modular monolith vs services, with reasons.

## 4. Key modules and interfaces [software-design-philosophy]
For each of the 3–5 most important modules:
- Alternatives considered (design it twice) and why this one was chosen.
- Interface (signatures + interface comments written first).
- What it hides (information hiding); what errors it defines away.

## 5. Data [data-intensive-systems]
- Load parameters (requests/s, read:write, data volume, growth) and latency targets (p50/p99).
- Data model choice (relational/document/graph) and why.
- System of record vs derived data (caches, search, analytics) and how each is kept in sync (CDC/outbox/events; no dual writes).
- Transactions: for each critical invariant, the isolation level or constraint that protects it.
- Replication/partitioning (if needed): model, key choice, consistency guarantees users get.
- Schema evolution rules and migration approach (expand → migrate → contract).
- Idempotency: which operations can be retried, and the idempotency-key design.

## 6. Production readiness [production-readiness]
- Integration-point table:

| Dependency | Timeout (connect/read) | Retries (idempotent?) | Circuit breaker | Bulkhead | Fallback |
|---|---|---|---|---|---|

- Capacity plan; back pressure (bounded queues); load shedding.
- Steady state: retention/purging for data, logs, caches, sessions.
- Observability: logs (structured, correlation IDs), metrics (RED/USE + business), traces, health checks, alerts and SLOs.
- Control plane: feature flags, kill switches, operator actions, governors on automation.
- Deployment: pipeline, environments, canary/blue-green, rollback, migrations.
- API versioning policy and contract tests.
- Security: authn/authz model, secrets management, least privilege, OWASP checks, dependency scanning.

## 7. Client and network performance [web-network-performance] (if applicable)
- Performance budget (LCP/INP/CLS targets, page weight, request count).
- Critical-path waterfall and round-trip count.
- Origins, CDN, protocol (HTTP/2/3), TLS.
- Caching policy table: resource type → headers.
- Real-time transport choice (fetch / SSE / WebSocket / WebRTC) per feature.
- Mobile considerations (batching, offline, battery).

## 8. Code, testing and change practices [clean-code, refactoring-code-smells, legacy-code-change]
- Naming and error-handling conventions; formatter/linter config.
- Test strategy: unit (fast, isolated), integration (adapters), contract, end-to-end (few); test data; CI time budget.
- Dependency injection and composition root; no work in constructors; third-party APIs wrapped.
- Branching/integration (trunk-based, feature flags); code review checklist.

## 9. Risks, open questions, decision log
| Decision | Options considered | Chosen | Why | Revisit when |
|---|---|---|---|---|

## 10. Delivery plan
Milestones as thin vertical slices through the architecture (walking skeleton first: one use case end to end, deployed, observable).
