# Data models, storage, encoding and partitioning (paraphrased)

## Data models
- **Relational**: good for many-to-one and many-to-many relationships and joins; the query optimiser chooses access paths. The object–relational impedance mismatch is real, but normalisation avoids duplicated, inconsistent data.
- **Document**: schema flexibility, locality for whole-aggregate reads (one-to-many trees, e.g., a résumé). Weak at many-to-many; joins move into application code. Updating a small part often rewrites the whole document; keep documents small.
- **Graph** (property graph, triple store): data where anything can relate to anything; recursive queries (Cypher, SPARQL, Datalog).
- **Schema-on-read vs schema-on-write**: like dynamic vs static typing. Schema-on-read helps with heterogeneous data and external formats; you still need to handle old shapes in code.
- **Declarative queries** (SQL) let the engine optimise and parallelise; imperative access code can't.

## Storage engines
- **Log-structured** (append-only segments → SSTables → LSM trees with compaction; Bloom filters for absent keys): high write throughput, good compression. Compaction can interfere with reads/writes at high percentiles; monitor it.
- **B-trees**: fixed-size pages updated in place; WAL for crash safety; predictable reads; each key in exactly one place (good for transactional locking).
- **Index types**: primary/secondary; clustered vs non-clustered (heap file); covering indexes; multi-column/concatenated; spatial (R-tree); full-text/fuzzy; in-memory databases (fast because they avoid encoding overhead, not just disk).
- **OLTP vs OLAP**: transaction processing (small reads/writes by key, user-facing) vs analytics (scans over many rows, aggregates). Keep analytics off the OLTP database: ETL/CDC into a warehouse; star/snowflake schemas.
- **Column-oriented storage**: store each column separately; compression (bitmap, run-length); vectorised processing; sort orders; materialised aggregates / data cubes. Writes are harder (LSM-style buffering).

## Encoding and evolution
- **Compatibility**: *backward* = new code reads data written by old code; *forward* = old code reads data written by new code (needed during rolling upgrades, and when old clients exist).
- **Language-native serialisation** (pickle, Java serialization): avoid for anything persisted or shared (security, versioning, lock-in).
- **JSON/XML/CSV**: ambiguity around numbers (large ints, floats), binary strings, optional schemas. Fine with discipline.
- **Thrift/Protocol Buffers**: field tags identify fields; you can add new *optional* fields with new tags; never reuse or change a tag; can't make a field required later; type changes are risky (truncation).
- **Avro**: writer's schema + reader's schema resolved by field name; add/remove only fields with defaults; good for dynamically generated schemas (DB dumps); schema registry/versioning.
- **Dataflow modes**: through databases (data outlives code; old rows read by new code, and new rows by old code during deploys; preserve unknown fields when rewriting records); through services (REST/RPC; RPC isn't a local call: timeouts, retries, idempotency, latency; version APIs and support old clients for a long time); through asynchronous messages (brokers decouple sender and receiver; message schema evolution matters; actors).
- **Rules of thumb**: add fields as optional with defaults; never rename or reuse; deprecate before removing; readers ignore unknown fields but preserve them when re-writing.

## Partitioning
- **Goal**: spread data and query load evenly; avoid **skew** and **hot spots**.
- **Key-range** partitioning: efficient range scans; risk of hot spots with sequential keys (timestamps). Prefix with another dimension (sensor ID + time) to spread writes.
- **Hash** partitioning: even spread; range queries scatter across partitions. Compound primary keys (hash on the first part, sort within the partition by the rest) give a useful middle ground.
- **Hot keys** (celebrity): split the key with a random suffix for writes, fan in on reads; only for the keys that need it.
- **Secondary indexes**: *document-partitioned* (local): writes stay local, reads scatter/gather (tail latency); *term-partitioned* (global): reads are efficient, writes touch several partitions and are often asynchronous.
- **Rebalancing**: don't use `hash mod N` (moves almost everything when N changes). Use a fixed number of partitions much larger than the node count; dynamic partitioning (split/merge by size); or partitions proportional to nodes. Prefer a human in the loop for automatic rebalancing (avoid cascading moves during overload).
- **Request routing**: any node forwards / routing tier / partition-aware clients; a coordinator (ZooKeeper) or gossip tracks the assignment.
