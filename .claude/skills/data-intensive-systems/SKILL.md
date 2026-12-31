---
name: data-intensive-systems
description: Use when designing or reviewing how an application stores, moves, and keeps data consistent — choosing databases or data models, schema evolution, indexes, replication, read replicas, sharding/partitioning, transactions and isolation levels, race conditions like lost updates or double booking, caches and search indexes kept in sync, message queues, Kafka/event streams, CDC, batch jobs, idempotency, distributed locks, clocks, consensus. Triggers include "which database should I use?", "will this scale?", "we have duplicate/missing records", "eventual consistency", "exactly once". Based on Martin Kleppmann's Designing Data-Intensive Applications.
---

# Data-intensive systems lens (Martin Kleppmann, *Designing Data-Intensive Applications*)

## Core idea

Most applications are limited by data, not CPU: how much there is, how complex it is, and how fast it changes. They're built from standard pieces (databases, caches, search indexes, streams, batch jobs) glued together by application code, and **the application code becomes responsible for the guarantees the combined system offers**. Get the guarantees right by understanding the trade-offs inside each piece:

- **Reliability**: keeps working correctly despite hardware faults, software bugs and human error.
- **Scalability**: has a reasonable way to cope with growth; describe load with concrete *load parameters* and performance with **percentiles** (p50, p99, p999), never averages alone.
- **Maintainability**: operable, simple, evolvable.

No tool is best at everything. The useful skill is knowing which guarantees you need (ordering, isolation, durability, freshness) and which component provides them, and where the gaps between components create bugs.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Choose data models, stores, replication, partitioning, pipelines | **Design** |
| Find data correctness, consistency or scaling bugs | **Review** |
| Fix races, sync problems, scaling bottlenecks | **Fix** |

---

## Mode 1 — Design

Work through these in order and record the decision with its trade-off:

1. **Load and performance targets.** Load parameters (requests/s, read/write ratio, data volume, fan-out, active users). Latency targets as percentiles. Expected growth. Which operations are on the critical path?
2. **Data model.** Relational (joins, many-to-many, strong schema), document (self-contained aggregates, one-to-many trees, locality), graph (highly connected data, recursive queries). Schema-on-write vs schema-on-read is a choice about where you enforce structure, not whether you have it.
3. **Storage and indexing.** OLTP vs analytics (OLAP, column stores, a separate warehouse). Log-structured (LSM: fast writes, compaction) vs B-tree (predictable reads, in-place updates). Which secondary indexes do the queries need? Every index slows writes.
4. **Encoding and evolution.** How do data and messages change over time while old and new code run side by side? Require **backward compatibility** (new code reads old data) and **forward compatibility** (old code reads new data). Prefer schema'd binary formats (Protobuf, Avro, Thrift) or disciplined JSON with field rules: add optional fields only, never reuse tags or names, don't change types.
5. **Replication.** Why: availability, latency, read throughput. Model: single-leader (simplest; failover is the hard part), multi-leader (multi-region, offline clients; needs conflict resolution), leaderless (quorums, `w + r > n`; needs read repair/anti-entropy). Sync vs async: async means **replication lag**, so decide which guarantees users need: read-your-writes, monotonic reads, consistent prefix reads.
6. **Partitioning (sharding).** Key-range (range scans, hot-spot risk) vs hash (even spread, no range scans). Pick a key that spreads load and keeps related data together; plan for hot keys (celebrity users). Secondary indexes: local (scatter-gather reads) vs global (cross-partition writes). Rebalancing strategy (fixed partition count or dynamic splitting), plus request routing.
7. **Transactions and isolation.** Which invariants span multiple records? What isolation does the database *actually* give by default (often read committed, not serializable)? Decide where you need serializable isolation, atomic operations, explicit locks or constraints. See the anomaly table in `references/consistency-and-transactions.md`.
8. **Distributed-systems assumptions.** Networks drop and delay packets unpredictably; timeouts can't tell a slow node from a dead one; clocks drift and jump; processes pause (GC, VM migration). So: no correctness that depends on wall-clock ordering; fencing tokens for leases/locks; idempotent operations for anything retried.
9. **Consistency needs.** Where do you truly need linearizability (leader election, uniqueness constraints, locks, cross-channel ordering)? Everywhere else, causal consistency or eventual consistency with clear rules is cheaper and more available. Use a consensus-backed coordinator (ZooKeeper/etcd) rather than inventing one.
10. **Derived data.** Caches, search indexes, materialised views, analytics: derive them from a **single system of record** through an ordered log (change data capture or event sourcing), not by having the application write to several stores (**dual writes**). Batch for recomputation over everything; streams for low-latency updates; both need idempotent, deterministic processing.

**Design output:** load/latency targets; a component table (system of record, derived stores, how each is kept in sync); the replication/partitioning choice with its consistency guarantees; the isolation level per critical operation; the schema evolution policy; failure assumptions (timeouts, idempotency, fencing).

---

## Mode 2 — Review

Hunt for these. Most are invisible in tests and show up under concurrency, failure or scale:

| Bug pattern | Signal in code | Consequence |
|---|---|---|
| **Lost update** | Read a value, compute in app, write it back (`x = get(); set(x+1)`) without atomic op/lock/CAS | Concurrent updates overwrite each other |
| **Write skew / phantoms** | Check-then-act across rows: "if no booking overlaps, insert booking"; "if ≥2 doctors on call, take myself off" | Invariant violated under snapshot isolation; double booking |
| **Assumed serializable** | Code relies on transactions for invariants but DB default is read committed / snapshot | Anomalies in production only |
| **Dual writes** | App writes DB then cache/search/queue/another service in sequence | Divergence on partial failure or races; stale cache forever |
| **Non-idempotent consumers** | At-least-once queue consumers that insert/charge/email without dedup keys | Duplicates on redelivery |
| **Read-after-write from replicas** | Write to leader, immediately read from a replica | User doesn't see their own change |
| **Wall-clock ordering** | `ORDER BY created_at` across nodes; last-write-wins by timestamp; TTL/lease logic on local clocks | Lost writes, wrong order, two lock holders |
| **Distributed lock without fencing** | Lease/lock from Redis/ZK, then write to storage without a fencing token | Paused process writes after its lease expired |
| **Hot partition** | Monotonic keys (timestamps, auto-increment) as partition key; one huge tenant | One shard overloaded |
| **Unsafe schema change** | Renaming/removing fields; changing types; required new fields; reusing enum values or tags | Old/new code break each other during rollout |
| **Averages as SLOs** | Dashboards show mean latency only | Tail latency (which users feel, amplified by fan-out) unseen |
| **Unbounded fan-out** | One request triggers N backend calls in sequence | Tail latency amplification |
| **Cross-system atomicity assumed** | "Charge card, then insert order" with no recovery path; 2PC across heterogeneous systems | Partial failures leave inconsistent state |
| **Exactly-once assumed** | Stream job writes side effects without idempotence or transactional output | Duplicates after restart |
| **Unbounded growth** | Tables/logs/topics with no retention or compaction | Storage and query time grow until something breaks |

For each finding, report the interleaving or failure sequence that triggers it. A concrete two-transaction timeline is more convincing than a principle.

```
### [CRITICAL] Lost update on inventory stock
- Where: app/orders/service.py:22-25
- Pattern: read-modify-write in application code (lost update)
- Timeline: T1 reads stock=5, T2 reads stock=5, T1 writes 4, T2 writes 4 → two units sold, one decremented
- Fix: single atomic statement `UPDATE inventory SET stock = stock - :q WHERE sku = :s AND stock >= :q`,
  check rows affected; or SELECT … FOR UPDATE inside a transaction. Effort: S
```

---

## Mode 3 — Fix

| Problem | Fixes (prefer the first that fits) |
|---|---|
| Lost update | Atomic update in the DB (`SET x = x + 1`, conditional `WHERE` checks) → compare-and-set with a version column → `SELECT … FOR UPDATE` → serializable isolation |
| Write skew / double booking | Unique or exclusion constraint in the DB → serializable isolation (SSI) → lock the rows that define the condition → **materialise the conflict** (create lockable rows such as time slots) |
| Dual writes | Transactional outbox (write the event in the same DB transaction; relay it) or change data capture from the DB's log; consumers update caches/indexes in log order |
| Duplicates from retries/redelivery | Idempotency keys stored with the effect (unique constraint); deterministic message IDs; dedup tables; idempotent operations (set, not increment) |
| Read-your-writes | Read from leader for a short window after the user's write, or track the last-write position and wait for the replica to catch up; sticky routing for monotonic reads |
| Wall-clock ordering | Logical clocks / version numbers / sequence from a single leader; version vectors for concurrent writes; keep clocks for display only |
| Lock safety | Fencing tokens (monotonic number from the lock service, checked by storage); use a consensus system for leases |
| Hot partition | Hash the key; add a random suffix for hot keys (and fan in on read); separate heavy tenants |
| Schema evolution | Add optional fields with defaults; never reuse names/tags; expand → migrate (backfill) → contract; readers tolerate unknown fields |
| Tail latency | Measure percentiles; parallelise fan-out; hedged requests; cap fan-out; cache |
| Cross-service workflows | Make each step idempotent; saga with compensating actions; an ordered log as the coordination point; avoid 2PC across heterogeneous systems |
| Stream exactly-once | Idempotent writes or atomic commit of output + offset; deterministic processing; checkpointing |

### Example: double-booking fix (PostgreSQL)

```sql
-- Before (app code): SELECT count(*) … overlapping; if 0 then INSERT …  → write skew under concurrency
-- After: let the database enforce the invariant
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE bookings ADD CONSTRAINT no_overlap
  EXCLUDE USING gist (room_id WITH =, tstzrange(starts_at, ends_at) WITH &&);
-- The INSERT now fails atomically on conflict; the app maps the error to "slot taken".
```

## Reference files

- `references/consistency-and-transactions.md` — isolation levels and anomalies (with the fix for each), replication-lag guarantees, conflict resolution, faults in distributed systems, linearizability vs causality, consensus and coordination.
- `references/storage-and-encoding.md` — data models, storage engines and indexes, OLTP vs OLAP, encoding formats and compatibility rules, partitioning and rebalancing.
- `references/derived-data.md` — system of record vs derived data, batch processing, stream processing, CDC, event sourcing, time and windows in streams, exactly-once via idempotence, and end-to-end correctness.
