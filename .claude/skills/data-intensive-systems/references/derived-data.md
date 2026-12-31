# Derived data: batch, streams, and end-to-end correctness (paraphrased)

## Systems of record vs derived data
- **System of record (source of truth)**: holds the authoritative version; each fact represented once (normalised).
- **Derived data**: caches, denormalised values, indexes, materialised views, ML features, analytics. Redundant; can be rebuilt from the source.
- Make the distinction explicit in every architecture: for each store, know whether it's a source or derived and how it's kept in sync.

## Batch processing
- Unix philosophy: small tools, uniform interface, composition, immutable inputs, outputs that become inputs.
- **MapReduce / dataflow engines (Spark, Flink batch)**: read immutable input, produce new output, no side effects, so failed tasks can be retried safely and outputs replaced atomically.
- **Joins in batch**: sort-merge (reduce-side), broadcast hash join (small side in memory), partitioned hash join; handle skewed keys specially.
- **Outputs**: build indexes or key-value stores as files and swap them in, instead of writing record by record into a live database from a batch job (overloads the DB, breaks all-or-nothing semantics).
- **Philosophy**: keep raw data; derive many views; reprocessing is how you fix bugs and evolve schemas.

## Stream processing
- **Messaging systems**: what happens when producers outpace consumers (drop, buffer, back pressure)? What happens when nodes crash (durability)?
- **Brokers**: AMQP/JMS-style (per-message ack, load-balanced delivery, messages deleted after ack, ordering not guaranteed with redelivery) vs **log-based** (Kafka-style: partitioned append-only log, consumer offsets, ordering per partition, replay possible, retention by size/time).
- **Change Data Capture (CDC)**: read the database's replication log and publish changes in order; derived systems (search, cache, warehouse) consume it. Initial snapshot + log offset; log compaction keeps the latest value per key so a new consumer can rebuild.
- **Event sourcing**: store immutable events describing what happened, at the application level; current state is a fold over events; snapshots for speed. Commands are validated before becoming events; once an event is written it's a fact.
- **State, streams and immutability**: the log is the source of truth, and DB state is a cache of its latest values. Immutability aids auditing, debugging, and deriving multiple read views (CQRS). Limits: data deletion for legal reasons (crypto-shredding, excision) and growth.
- **Uses of stream processing**: complex event processing, stream analytics (windows, approximate algorithms), maintaining materialised views, search on streams, event-driven services.

### Time in streams
- **Event time vs processing time**: use event time for correctness; processing time can be skewed by backlogs and restarts.
- **Stragglers**: decide how long to wait for late events; emit corrections if needed.
- **Whose clock?** Device clocks are unreliable: log device event time, device send time, and server receive time to estimate offset.
- **Window types**: tumbling, hopping, sliding, session.

### Stream joins
- Stream–stream (e.g., search → click within a window): buffer both sides by key within the window.
- Stream–table (enrichment): keep a local copy of the table, updated via CDC.
- Table–table (maintaining a materialised join, e.g., a timeline cache).
- **Time-dependence**: joins with slowly changing data need versioning (which tax rate applied at the time of sale?).

### Fault tolerance and exactly-once
- Microbatching and checkpointing provide exactly-once *within* the framework.
- Side effects outside it (DB writes, emails, payments) need **idempotence** (set operations, store the input offset/message ID with the write, dedup table) or **atomic commit** of output + offset.
- Rebuilding state after failure: replay from the log, or restore a state snapshot.

## End-to-end correctness (also covered in the book's later chapter)
- Guarantees in one component don't compose automatically. Exactly-once in the broker doesn't stop a client from submitting twice.
- **End-to-end argument**: duplicate suppression, integrity checks and idempotence must be implemented at the endpoints (e.g., a client-generated request ID carried all the way to the database's unique constraint).
- **Enforcing constraints with logs**: uniqueness via a partitioned log where a single consumer per partition decides deterministically; multi-partition operations as a sequence of single-partition steps with request IDs.
- **Timeliness vs integrity**: users tolerate stale reads (timeliness) far more than lost or corrupted data (integrity). Design integrity in strictly; relax timeliness where you can, with compensations (apologies) for rare violations.
- **Trust but verify**: auditing, checksums, recomputation from the log to check derived state.
