# Design for production, deployment and operations (paraphrased)

## Foundations
- **Networking:** production hosts often have several network interfaces (admin, backup, production traffic). Bind listeners to the right interface explicitly; don't assume one NIC. Use DNS names, not IPs, in config.
- **Hosts, VMs, containers:** clocks drift on VMs (don't rely on local wall clock for ordering); containers are ephemeral, so no local state that matters, configuration injected at start, logs to stdout or a shipper.

## Processes on machines
- **Code:** build artifacts once; deploy the same artifact everywhere; no hand-patched production code; reproducible builds with pinned dependencies (from a trusted, private mirror where possible).
- **Configuration:** separate config from code; keep it in version control; don't co-locate it with the install directory; name properties by purpose (`authentication_server`), not by implementation detail; avoid environment-specific property names baked into code. Secrets go in a vault or the platform's secret manager, never in config files in the repo.
- **Transparency:**
  - *Logging*: log levels that mean something (ERROR = someone must act); a consistent, machine-parseable format; correlation/transaction IDs across services; human-readable messages that say what to do; log to a known place and ship centrally.
  - *Instance metrics*: request rates, latency percentiles, errors, pool usage, queue depth, GC, threads.
  - *Health checks*: report version, uptime, dependency status, and whether the instance should receive traffic. Separate liveness from readiness.

## Interconnect
- **DNS:** use it for service discovery carefully; DNS servers are integration points too (TTLs, caching, failure).
- **Load balancing:** health-check-driven; consider least-connections; beware sticky sessions; LBs are bulkhead and shed-load points.
- **Demand control:** reject work as early as possible; know how your system behaves when demand exceeds capacity (listen queues fill, then connections are refused or time out). Use back pressure and load shedding.
- **Network routing / service discovery / virtual IPs:** know which path traffic takes; discovery systems need their own resilience.

## Control plane
- Decide how much control-plane machinery you need. It's a cost centre, so match it to scale.
- **Mechanical advantage:** automation changes many things at once, so add governors.
- **System-wide transparency:** real-user monitoring, business metrics (orders/min, revenue at risk), the relationship between technical and economic signals. Collect logs and metrics centrally.
- **Configuration services and provisioning:** treat them as critical dependencies with their own failure modes.
- **Command and control:** expose operator actions: drain, reset circuit breakers, adjust pool sizes and timeouts, flush caches, toggle features, pause background jobs. Prefer scriptable APIs to GUIs.

## Security
- **OWASP Top 10** as a baseline checklist. The book walks through the 2017-draft list: injection; broken authentication and session management; cross-site scripting; broken access control (deter URL probing, authorise access to each object); security misconfiguration; sensitive data exposure; insufficient attack protection; cross-site request forgery; components with known vulnerabilities; underprotected APIs. Check the current OWASP list too, since it has been revised since then.
- **Least privilege:** each service account has only the permissions it needs; separate accounts per service.
- **Configured passwords:** never in source or plain config files; use a vault/secret manager; rotate.
- **Security is ongoing:** patching, dependency scanning, threat modelling as the system changes.

## Design for deployment
- Assume many machines and frequent deploys; planned downtime is a myth worth eliminating.
- **Automated deployments**, built so the same pipeline deploys to every environment.
- **Continuous deployment** where possible; small changes are lower risk.
- **Phases of a zero-downtime rollout:**
  1. *Preparation / expansion*: additive schema changes (new tables, new nullable columns), shims that let old and new code coexist, new endpoints alongside old ones.
  2. *Rollout*: canary first, then rolling; drain connections before stopping an instance; health-check gates.
  3. *Cleanup / contraction*: remove old columns, shims and endpoints only after no running code needs them.
  Schemaless stores still need migrations: write code that reads old and new document shapes, migrate lazily or in batches.
  Web assets: version them (content hashes) so old and new pages can load their own assets during rollout.
- **Deploy like the pros:** deployments should be boring and routine; every manual step is a risk.

## Handling versions
- **Help others handle your versions:** never break consumers without warning; add fields rather than change them; version the API (URL, header, or content type) when you must break; support old versions for a published period; publish changes clearly. Test with consumers' contract tests.
- **Handle others' versions:** don't trust that providers follow their own spec; validate and handle unexpected fields and values; be liberal in what you accept; pin and test against the versions you rely on; contract tests against providers.

## Systemic problems: adaptation
- **Convex returns:** small, frequent, reversible changes beat big-bang releases.
- **Process and organisation:** platform teams providing self-service; painless releases; retire (kill) services that no longer earn their keep; team-scale autonomy; beware efficiency drives that remove slack.
- **System architecture:** evolutionary architecture with loose coupling; explicit context in messages (full URLs, IDs with type) so consumers don't need hidden knowledge; create options (modular components that can be swapped, split or combined).
- **Information architecture:** messages, events and commands as distinct things; one service of record per concept; use URLs as identifiers; avoid shared databases between services.

## Load testing and launch
- Model real traffic: bots, crawlers, users who abandon sessions, clients without cookies (each creating a new session), bursts at promotion time.
- Test the testing gap: tests usually cover the happy path at modest scale. Ask what traffic production will really send.
- Run soak tests for hours/days to expose steady-state problems (leaks, growth, log volume).

## Chaos engineering
- Prerequisites: good observability, the ability to roll back, and a culture that treats incidents as learning.
- Design experiments: a hypothesis about steady-state behaviour, a small blast radius, a stop button, and measuring what happens.
- Inject faults: kill instances, add latency, drop packets, fail dependencies, exhaust resources. Start in staging, graduate to production carefully.
- Disaster simulations / game days: practise failover and recovery with people, not just machines.

## Launch checklist (condensed)

- [ ] Every outbound call has connect + read timeouts; pools have checkout timeouts
- [ ] Circuit breakers on integration points, with metrics and manual control
- [ ] Retries only for idempotent operations, with backoff + jitter and a cap
- [ ] Bulkheads: separate pools for critical dependencies
- [ ] All queries/APIs bounded and paginated; request size limits
- [ ] Caches bounded with TTL; queues bounded (back pressure)
- [ ] Load shedding at the edge (429/503 + Retry-After)
- [ ] Log rotation, data purging, session limits
- [ ] Structured logs with correlation IDs; latency percentile and error metrics; dashboards and alerts
- [ ] Liveness and readiness endpoints
- [ ] Config outside the artifact; secrets in a vault; same artifact for all environments
- [ ] Zero-downtime deploy; expand/contract migrations; canary + automated rollback
- [ ] API versioning policy; consumer/provider contract tests
- [ ] OWASP baseline; least privilege; dependency scanning
- [ ] Load test with realistic traffic; soak test; failure-injection harness
- [ ] Operator controls: drain, feature flags, breaker reset, pause jobs; governors on automation
