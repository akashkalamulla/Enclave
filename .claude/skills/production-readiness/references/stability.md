# Stability antipatterns and patterns (paraphrased)

## Antipatterns

**Integration Points.** Every socket, process, pipe or remote call can hang, refuse, reset, return garbage or answer slowly. Failures come in many forms: connection refused, packets dropped, TCP handshake completing but no response, partial responses, HTML error pages where JSON was expected, firewalls silently dropping idle connections. *Detect:* list every outbound call; check timeouts, error handling, response validation. *Counter:* Timeouts, Circuit Breaker, Bulkheads, Decoupling Middleware, Handshaking, Test Harness. Be defensive: assume the other side is hostile.

**Chain Reactions.** In a horizontally scaled layer, one instance fails (leak, race, resource exhaustion), its load shifts to the others, which then fail faster. *Detect:* resource leaks, load-dependent bugs, no per-instance health. *Counter:* Bulkheads (partition servers), Circuit Breaker, Let It Crash with fast restart, fixing the leak.

**Cascading Failures.** A failure in one layer moves to the calling layer, usually through blocked threads waiting on the failed one. *Detect:* resource pools without checkout timeouts; synchronous calls on request threads to slow services. *Counter:* Timeouts, Circuit Breaker. Integration points without these are the "cracks" a cascade jumps through.

**Users.** Users consume memory (sessions), do surprising things (deep links, double submits, scraping, refreshing), and some are malicious. Bots and crawlers can dominate traffic. *Counter:* keep sessions small or stateless; treat session data as a purgeable cache; rate-limit by client; design expensive pages to be cacheable; test with realistic, ugly traffic.

**Blocked Threads.** The most common proximate cause of hangs: threads wait forever on a lock, a pool, or a remote call. Often shows up only under load or after a dependency fails. *Detect:* synchronized/locked code that does I/O; pools with unbounded wait; third-party libraries with their own hidden pools; thread dumps. *Counter:* Timeouts on every wait, prefer well-tested library pools, no I/O inside locks, Circuit Breaker.

**Self-Denial Attacks.** The organisation DDoSes itself: a promotion email to millions with a deep link to an uncached page, a feature launch, cache expiry. *Counter:* keep lines of communication open with marketing; make promotions go to static/cached landing pages; shared-nothing architecture; queue and throttle.

**Scaling Effects.** Things that work at small scale break at large scale: point-to-point communication (n² connections), shared resources (one DB, one lock service) that every instance hits, chatty cache invalidation. *Counter:* message brokers or pub/sub instead of point-to-point; shared-nothing design; test at production-like scale.

**Unbalanced Capacities.** Front ends can generate far more concurrent requests than back ends can serve (thousands of web threads vs. a hundred DB connections). A surge passes straight through. *Counter:* throttle at the boundary, Circuit Breaker, back pressure, load shedding, capacity tests at the boundaries between tiers.

**Dogpile.** Many clients do the same thing at the same moment: all servers restart and warm caches together, cron jobs fire on the hour, retries synchronise after an outage. *Counter:* jitter on timers and retries, randomised cache TTLs, staggered restarts, request coalescing (single-flight) for cache misses.

**Force Multiplier.** Automation amplifies errors: a control plane sees "no instances healthy" (because monitoring is broken) and kills everything, or scales to zero. *Counter:* Governors: rate limits, sanity checks, human confirmation for large or destructive changes; make automation slow down rather than speed up when things look wrong.

**Slow Responses.** A slow response ties up resources on both sides longer than a fast failure would, so slow is worse than down. Causes: memory pressure, resource contention, unbounded results, network trouble. *Counter:* fail fast when you can't meet the latency target; timeouts; monitor latency percentiles, not averages.

**Unbounded Result Sets.** A query that returned 10 rows in testing returns 10 million in production; a dependency returns more data than expected. *Counter:* LIMIT/pagination on every query and API; cap fan-out; validate response sizes from others; test with production-sized data.

## Patterns

**Timeouts.** The first line of defence. Apply to connections, reads, pool checkouts, locks, and whole operations (a time budget across retries). Use them with Circuit Breaker: timeouts detect the problem, breakers stop hammering it. Delayed retries are fine for queued work, but don't retry immediately on the request thread; the dependency is likely still sick.

**Circuit Breaker.** Wrap an integration point. *Closed*: calls pass; failures counted. *Open* (after a threshold within a window): calls fail immediately, optionally with a fallback. *Half-open* (after a cool-off): allow a trial call; success closes, failure reopens. Track failure density (failures per time window), not lifetime counts. Expose state changes as events and metrics; allow operators to trip or reset manually. Decide the fallback per use case: cached data, a default, a degraded feature, or a clear error.

**Bulkheads.** Partition resources so a failure exhausts only one partition: separate pools per dependency, separate server groups for different clients (so one bad API consumer can't take down your main site), cells/shards of the whole stack. Trade-off: less efficient pooling.

**Steady State.** Anything that accumulates needs an automatic purge: data (archive or delete on a schedule, and test that the purge itself performs), logs (rotation, size limits, central shipping), in-memory caches (bounded, with expiry; caches that leak are memory leaks). Minimise manual "fiddling" with production. Each manual intervention is a chance for error.

**Fail Fast.** If a request is going to fail, fail before spending resources: check circuit breakers and resource availability up front, validate input at the edge, and reject early when you can't meet the SLA. Report a resource failure differently from an input failure.

**Let It Crash.** For components with small blast radius, fast restart and a supervisor (actors, containers, process managers), restarting to a clean state beats complicated in-process recovery. Needs isolation, fast startup, supervision and a way to rebuild state.

**Handshaking.** Let a server signal it can't take more work (e.g., health checks that report "busy", HTTP 503, rejecting connections), so callers or load balancers back off. Costs an extra round trip in some protocols; worth it at boundaries.

**Test Harnesses.** A fake remote system that misbehaves on purpose: accepts and never responds, responds byte by byte, returns garbage, refuses connections, closes mid-response. Use it to verify timeouts, breakers and error handling. Different from mocks: it exercises the real network stack.

**Decoupling Middleware.** Asynchronous messaging (queues, pub/sub, event logs) decouples the caller from the callee in time and availability. Choose the coupling level consciously: synchronous calls (tightest), message queues, pub/sub, event logs (loosest). Asynchrony costs complexity and eventual consistency.

**Shed Load.** When demand exceeds capacity, refuse some requests quickly (HTTP 503 with Retry-After) instead of letting everyone time out. Shed as early as possible (load balancer, gateway). Use latency or queue depth as the trigger.

**Create Back Pressure.** Bounded queues between components: when full, the producer blocks or gets an error, so overload propagates backward to where it can be handled, instead of hiding in an ever-growing queue. Applies inside a process and across services (reactive streams, TCP flow control, queue limits).

**Governor.** Slow down automation and require confirmation for dangerous actions: rate limits on scale-down, limits on the percentage of a fleet changed at once, a "do you really want to delete 90% of instances?" check. Keeps a force multiplier from becoming an outage.

## Combining them

A typical hardened call path: edge rate limiting / shed load → bounded request queue (back pressure) → handler → fail-fast check (breaker state, input) → client with bulkheaded pool → timeout → circuit breaker → retry with backoff+jitter (idempotent only) → fallback → metrics and logs at each step.
