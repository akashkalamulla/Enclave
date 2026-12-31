# Consistency, transactions and distributed-system faults (paraphrased)

## ACID, precisely
- **Atomicity**: all-or-nothing on failure (abortability), not about concurrency.
- **Consistency**: application invariants hold; mostly the application's job, with the DB's help (constraints).
- **Isolation**: concurrent transactions don't interfere; the strength varies a lot by level.
- **Durability**: committed data survives crashes (fsync, replication); never absolute.

## Isolation levels and anomalies

| Anomaly | What happens | Read committed | Snapshot isolation (often called "repeatable read") | Serializable |
|---|---|---|---|---|
| Dirty read | See another txn's uncommitted write | prevented | prevented | prevented |
| Dirty write | Overwrite another txn's uncommitted write | prevented | prevented | prevented |
| Read skew (non-repeatable read) | See different parts of the DB at different points in time (e.g., backup or report sees inconsistent totals) | **possible** | prevented | prevented |
| Lost update | Two read-modify-write cycles; one overwrites the other | **possible** | possible in many DBs (PostgreSQL's repeatable read detects it; MySQL InnoDB's doesn't) | prevented |
| Write skew | Two txns read the same condition, each writes a different object, and the invariant breaks | **possible** | **possible** | prevented |
| Phantom | A write in one txn changes the result of a search query in another | **possible** | read-only queries are safe; read-write phantoms cause write skew | prevented |

Database defaults: many default to read committed (PostgreSQL, SQL Server, Oracle). Names are inconsistent between vendors ("repeatable read" means different things), so check the docs for the exact guarantees.

### Fixes by anomaly
- **Read skew**: snapshot isolation (MVCC) for long reads, backups and analytics.
- **Lost update**: atomic write operations (`UPDATE … SET n = n + 1`); explicit locking (`SELECT … FOR UPDATE`); automatic detection (some DBs abort under snapshot isolation); compare-and-set (`UPDATE … WHERE version = :v`); for replicated data, commutative operations or conflict-aware merging (last-write-wins loses updates).
- **Write skew / phantoms**: serializable isolation; lock the rows the decision depends on (`FOR UPDATE`); DB constraints (unique, exclusion); **materialising conflicts** (pre-create rows, e.g., one per room-timeslot, so there's something to lock), as a last resort.

### Serializability implementations
- **Actual serial execution**: single-threaded, transactions as stored procedures, data in memory, partition for scale. Fast if transactions are short.
- **Two-phase locking (2PL)**: readers block writers and vice versa; predicate/index-range locks for phantoms. Correct, but latency is unpredictable and deadlocks are common.
- **Serializable snapshot isolation (SSI)**: optimistic; detects stale reads and writes that affect prior reads at commit and aborts. Good performance under low contention; transactions must be retried on abort.

## Replication

### Leaders and followers
- Synchronous followers guarantee an up-to-date copy but block on failure. Usually one sync follower plus the rest async ("semi-synchronous").
- **Failover pitfalls**: lost writes when an async follower is promoted; split brain (two leaders); timeouts too short (needless failovers) or too long (slow recovery); conflicts with other stores that used now-discarded IDs.
- Replication log implementations: statement-based (non-determinism problems), write-ahead log shipping (couples to storage format), logical/row-based (good for CDC), trigger-based (flexible, more overhead).

### Replication lag guarantees
- **Read-your-writes**: after a user writes, their reads reflect it. Read user-editable data from the leader; read from the leader for a time window after a write; track the client's last write timestamp/position and use a replica at least that fresh. Cross-device is harder (centralise the metadata).
- **Monotonic reads**: a user never sees time go backward. Route each user to the same replica.
- **Consistent prefix reads**: causally related writes are seen in order. Write causally related data to the same partition, or track causal dependencies.

### Multi-leader and leaderless
- Use cases: multi-datacenter, offline clients, collaborative editing.
- **Conflict handling**: avoid conflicts (route each record to one home leader); converge (last-write-wins loses data; merge values; record conflicts for the application or user to resolve); CRDTs and operational transformation for automatic merges.
- **Leaderless (Dynamo-style)**: write to `w` nodes, read from `r`, with `w + r > n` for overlap. That's still not linearizable (edge cases: sloppy quorums, concurrent writes, partial failures). Read repair and anti-entropy fix stale replicas.
- **Detecting concurrent writes**: "happens-before" vs concurrent; version numbers per key; **version vectors** across replicas; siblings that the app merges.

## Trouble with distributed systems

- **Partial failures** are normal: some parts work while others are broken, unpredictably.
- **Unreliable networks**: requests and responses can be lost or delayed arbitrarily; you can't distinguish a lost request, a dead node, or a slow response. Timeouts are the only detector. Choose them from measured response-time distributions; consider adaptive timeouts.
- **Unbounded delays**: queueing in switches, OS buffers, TCP retransmits, noisy neighbours.
- **Unreliable clocks**: time-of-day clocks can jump (NTP), drift, and differ between nodes; monotonic clocks are only good for durations on one node. Don't order events across nodes by timestamp (last-write-wins will silently drop writes). Clock readings have a confidence interval; few systems expose it.
- **Process pauses**: GC, VM suspension, swapping and context switches can pause a process for seconds. It may not know it paused. A node holding a lease may resume after the lease has expired.
- **Fencing tokens**: the lock service issues a monotonically increasing token with each lease; the storage service rejects writes with an older token. Protects against paused or confused clients.
- **Knowledge is by majority**: a node can't trust its own judgement of whether it's alive or the leader; decisions require a quorum.
- **Byzantine faults** (nodes lying) mostly matter for adversarial settings, not typical server-side systems; still validate inputs from clients.
- **System models**: synchronous / partially synchronous / asynchronous timing; crash-stop / crash-recovery / Byzantine faults. Most practical systems assume partial synchrony with crash-recovery.

## Consistency and consensus

- **Eventual consistency** is a weak guarantee: it says nothing about when.
- **Linearizability**: the system behaves as if there were one copy of the data and every operation is atomic. Needed for leader election and locks, uniqueness constraints, and cross-channel timing dependencies (e.g., a message queue notification racing a storage write). Costs availability under network partitions and adds latency.
- **CAP** is often misused: during a partition, choose linearizability or availability. It says nothing about latency or other faults, so it's of limited use for design.
- **Causality** is weaker but available: a causally consistent system preserves happens-before. Tracking causality: version vectors; **Lamport timestamps** give a total order consistent with causality, but you can't know at write time whether you've "won" (no uniqueness decisions on them alone).
- **Total order broadcast**: messages delivered reliably, in the same order, to all nodes. Equivalent to consensus. Can implement linearizable compare-and-set and serializable transactions (via a log).
- **Two-phase commit (2PC)**: atomic commit across nodes, but the coordinator is a single point of failure; in-doubt participants hold locks until it recovers. XA across heterogeneous systems amplifies failures. Prefer avoiding distributed transactions across different technologies.
- **Consensus** (Raft, Paxos, Zab): nodes agree on a value despite failures, with a majority. Use it via a coordination service (ZooKeeper, etcd): linearizable compare-and-set, total ordering, failure detection (ephemeral nodes), change notifications, leader election, service discovery, partition assignment. Don't implement consensus yourself.
