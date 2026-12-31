---
name: production-readiness
description: Use when preparing a service or app for production, reviewing it for outage risk, or designing how it handles failure and load — timeouts, retries, circuit breakers, bulkheads, back pressure, load shedding, connection pools, unbounded queries/caches, cascading failures, health checks, logging/metrics, configuration, zero-downtime deployment, API versioning, chaos testing. Triggers include "is this production ready?", "why did it go down?", "make this resilient", "it hangs when X is slow", "post-mortem", "launch checklist". Based on Michael Nygard's Release It! (2nd ed.).
---

# Production readiness lens (Michael T. Nygard, *Release It!*, 2nd ed.)

## Core idea

Passing QA doesn't mean surviving production. In production, every integration point eventually fails: slowly, partially, or with garbage. Users and bots behave strangely, load comes in surges, and small faults grow. A **fault** becomes an **error** becomes a **failure** as cracks spread between layers and systems. You can't prevent all faults, so design the system to **contain** them: keep a failure in one place, degrade gracefully, recover automatically, and give operators visibility and control.

Stability antipatterns are how cracks spread; stability patterns are how you stop them. The most common proximate cause of outages is **blocked threads**, usually waiting on an **integration point** with no timeout.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Design a new service/system to survive production | **Design** |
| Audit existing code or architecture for outage risk | **Review** |
| Harden code after an incident or audit | **Fix** |

---

## Mode 1 — Design

Answer these before building, and write the answers down (a short production-readiness doc):

1. **Integration points.** List every outbound call: HTTP, DB, cache, queue, third-party SDK, DNS, file share. For each: what happens if it's down, slow (30 s responses), returns garbage, or refuses connections? Decide the timeout, the retry policy, the fallback, and the circuit-breaker policy.
2. **Capacity and demand.** Expected and peak load, request mix, data growth. Where are the queues, and what happens when they fill? Decide **back pressure** (bounded queues that block or reject) and **load shedding** (reject early with 503 / `Retry-After` when overloaded). Check for unbalanced capacities: a front end with 3,000 threads calling a back end with 300.
3. **Bulkheads.** Which resources must be isolated so one bad consumer or dependency can't exhaust them for everyone? Separate thread/connection pools per dependency, separate instances per critical client, cell-based deployment.
4. **Steady state.** Everything that accumulates must have a purge mechanism: logs (rotation, retention), data (archival, TTLs), caches (bounded size and expiry), sessions, temp files. A system should run indefinitely without human intervention.
5. **Fail fast.** Validate inputs and check resource availability (circuit state, pool capacity) *before* doing expensive work.
6. **Let it crash** (where the platform supports it): for components with fast, clean restarts and supervisors, prefer restarting to a known-good state over complicated in-process recovery.
7. **Transparency.** Logs (structured, with correlation IDs, levels meaning something), metrics (per instance and system-wide: latency percentiles, error rates, saturation, pool usage, queue depth, business KPIs), health checks (liveness vs readiness), traces.
8. **Control plane.** What operators can do without a deploy: feature flags, kill switches, adjusting pool sizes and timeouts, draining an instance, flushing caches. Put a **governor** on automation (rate limits and a human check on destructive actions) so a script can't scale everything to zero.
9. **Configuration.** Keep config outside the build artifact, the same artifact in every environment, secrets in a secret store, names that say what they do. Immutable infrastructure where possible.
10. **Deployment.** Zero-downtime by design: rolling or blue/green or canary; database changes in **expand → migrate → contract** phases; backward- and forward-compatible changes; drain connections before stopping instances; automated rollback.
11. **Versioning.** Be liberal in what you accept and conservative in what you send; add, never break; version APIs explicitly; run consumer contract tests. Treat others' APIs as untrusted: validate responses.
12. **Security.** OWASP Top 10 basics, least privilege for service accounts, no passwords in config files or code, security as an ongoing process (patching, dependency scanning).
13. **Testing for production.** Realistic load tests (including bots, crawlers, abandoned sessions, cookie-less clients), soak tests for steady state, test harnesses that simulate misbehaving dependencies, and later chaos experiments.

**Design output:** an integration-point table (dependency → timeout, retries, breaker, bulkhead, fallback), a capacity/back-pressure plan, a steady-state table, the observability plan, the control-plane list, and the deployment/migration strategy.

---

## Mode 2 — Review

### Procedure

1. **Scan for candidates:** `python3 scripts/scan_resilience.py <repo>` flags calls without timeouts, unbounded queries/caches/queues, swallowed errors, fixed-delay retries, SQL built by string formatting, hard-coded secrets/endpoints, and missing health checks or breakers. Confirm each hit by reading the code.
2. **Trace every integration point** by hand: client construction (pool size, timeouts), call sites (retry? breaker? fallback?), error handling (does a failure surface or vanish?).
3. **Walk the antipatterns** (table below; detail in `references/stability.md`).
4. **Check operations readiness** with `references/operations.md`: config, logging, metrics, health checks, deployment, versioning, security.
5. **Rank by blast radius**: anything that can take down the whole system (blocked threads, cascading failure, self-denial, unbounded results on hot paths) outranks local issues.

### Stability antipatterns (what to hunt for)

| Antipattern | Signals in code/architecture |
|---|---|
| Integration Points | Outbound calls without timeouts, breakers or fallbacks; trusting response shape |
| Chain Reactions | Load-balanced peers where one failure shifts load to the rest; memory leaks or race conditions that trigger under load |
| Cascading Failures | Upstream threads blocked on a slow downstream; shared pools exhausted |
| Users | Large sessions in memory; no protection against bots/scrapers; expensive pages without caching |
| Blocked Threads | Synchronized/locked sections around remote calls; pool checkouts without timeouts; homegrown connection pools |
| Self-Denial Attacks | Marketing blasts or cache expiry sending everyone at once; no warning to ops |
| Scaling Effects | Point-to-point connections that grow O(n²); shared resources every instance hits |
| Unbalanced Capacities | Front-end capacity far above back-end capacity; no throttling between them |
| Dogpile | Synchronized timers (cron at :00), simultaneous cache expiry, retry storms after an outage |
| Force Multiplier | Automation that acts on bad data at scale (scale-down to zero, mass delete) |
| Slow Responses | Slow is worse than down; responses that slow down instead of failing |
| Unbounded Result Sets | Queries/APIs without limits or pagination; "it's always been small" tables |

### Report format

```
### [CRITICAL] Pricing call has no timeout — one slow dependency can block every checkout thread
- Where: app/orders/service.py:17 requests.get("http://pricing/…")
- Antipattern: Integration Points → Blocked Threads → Cascading Failure
- Evidence: requests waits indefinitely by default; called inside the request thread with no breaker
- Impact: if pricing stalls, all worker threads block within minutes; checkout goes down
- Fix: connect/read timeouts (e.g., 0.5 s / 2 s), circuit breaker around the client, fallback to last known
  price (bounded cache) or fail fast with a clear error; separate connection pool (bulkhead). Effort: S
```

---

## Mode 3 — Fix

Apply in this order. The first few remove most outage risk:

1. **Timeouts everywhere**: connect and read timeouts on every outbound call, pool checkout timeouts, statement timeouts in the DB. Pick values from the dependency's real latency (e.g., its p99.9 plus margin), not defaults.
2. **Circuit breakers** around each integration point: open after a failure threshold, fail fast while open, half-open probe to recover; expose breaker state as a metric and an operator control.
3. **Retries done safely**: only for idempotent operations; exponential backoff **with jitter**; a cap on attempts and a total time budget; never retry when the breaker is open; deduplicate with idempotency keys.
4. **Bulkheads**: a separate pool (threads, connections, semaphores) per dependency or tenant class.
5. **Bound everything**: result sets (LIMIT/pagination), caches (max size + TTL), queues (max length → back pressure), request bodies, batch sizes.
6. **Back pressure and load shedding**: reject early with 429/503 and `Retry-After` when queues are full or latency targets are exceeded; protect the cheapest place in the stack.
7. **Steady state**: log rotation, data purging jobs, session limits.
8. **Transparency**: structured logs with correlation IDs, metrics for each integration point (latency percentiles, errors, timeouts, breaker state, pool saturation), health endpoints (liveness = process OK; readiness = can serve, dependencies reachable).
9. **Safer deployment**: expand/contract migrations, connection draining, canaries, feature flags.
10. **Harness tests**: a fake dependency that is slow, hangs, returns garbage or resets connections; prove the fixes work.

### Example: hardened outbound call (Python)

```python
import random, time, requests

session = requests.Session()                                     # shared pool, reused connections
session.mount("https://", requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=20))
breaker = CircuitBreaker(failure_threshold=5, reset_timeout=30)  # e.g., pybreaker or your own

def get_price(sku: str) -> Money:
    if not breaker.allows_request():
        return last_known_price(sku)            # fallback: bounded, TTL'd cache; or raise PricingUnavailable
    for attempt in range(3):                    # GET is idempotent, so retrying is safe
        try:
            r = session.get(f"{PRICING_URL}/price/{sku}", timeout=(0.5, 2.0))   # (connect, read) seconds
            r.raise_for_status()
            breaker.record_success()
            return Money.parse(r.json()["price"])                              # validate the shape
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
            breaker.record_failure()
            if attempt == 2 or not breaker.allows_request():
                log.warning("pricing unavailable", extra={"sku": sku, "error": str(e)})
                return last_known_price(sku)
            time.sleep(min(2.0, 0.1 * 2 ** attempt) * random.uniform(0.5, 1.5))  # backoff + jitter
```

## Reference files

- `references/stability.md` — each antipattern and pattern in detail: how it fails, how to detect it, how to apply the fix, and gotchas.
- `references/operations.md` — design for production (networking, processes, configuration, transparency, control plane, security), deployment (expand/contract, rollout phases), versioning, adaptation, load testing, chaos engineering, and a launch checklist.
- `scripts/scan_resilience.py` — candidate finder for stability and security gaps across Python, JS/TS, Java/Kotlin, Go, C#.
