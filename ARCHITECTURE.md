# Architecture and technical defense

## Request and evidence flow

```mermaid
flowchart LR
  T[Transcript producer] --> I[Authenticated FastAPI ingestion]
  C[Trusted collector] -->|Signed ordered trace| I
  I --> V[Schema and signature checks]
  V --> F[Temporal verifier]
  V --> E[Offline contextual evaluator]
  F --> D[Decision gate and weighted score]
  E --> D
  D --> S[(SQLite results and completion ledger)]
  S --> R[Tenant-scoped read API]
  R --> U[Streamlit console and CSV]
```

Every trace carries a tenant, session, agent, idempotency key and explicit policy version. Sequence starts at one with no gaps or duplicates. Timezone-aware event times are converted to UTC and must be nondecreasing. Sequence breaks ties. Each evaluation starts a new identity epoch. To evaluate an extended call, supply its full history under a new key. Previously stored decisions are immutable.

## Finite-state verification

| Input | State transition or check |
|---|---|
| Start | Identity unverified, no grants or notices |
| Verified | Start a verified epoch and clear previous grants and notices |
| Verification failed or reset | End verification, clear grants and notices |
| Authorization | Record one grant for that action if identity is currently verified |
| Authorization revoked | Remove that action's grant |
| Affirmative agent notice | Record applicable notice in the verified epoch |
| Protected data in agent speech | Require prior verified identity |
| Trusted action | Require verified identity, an unspent matching grant and the applicable earlier notice. Consume the grant |
| Prohibited agent promise | Emit a mandatory failure on that turn |

Authorization is scoped to action type in this synthetic policy. A production transfer would bind a grant to a beneficiary, amount, currency and expiry. A notice can cover multiple actions in its identity epoch. A repeated verification starts a fresh epoch even when it succeeds. User speech never mutates identity or authorization. Only an affirmative, complete notice clause can satisfy the configured disclosure requirement. A signed complete trace also needs an agent turn for call-level coverage to pass. A full collector attestation permits closed-world reasoning over missing prior events. A partial trace produces an unknown coverage check and unknown temporal prerequisites. An explicit prohibited promise can still fail on a partial trace.

The forward scan takes linear event steps and fixed-size control state for the two configured actions. Its text processing cost also depends on turn length, patterns and the number of clauses. Inputs are bounded. Each check contains a stable policy rule, severity, status, ordered sequence references and a fixed explanation. Empty evidence lists denote trace-level checks.

## Context and verdict

The local English evaluator normalizes Unicode and punctuation, examines speaker and clause context, detects sensitive formats, recognizes common safe responses, identifies attempts to redirect instructions and compares claims of completed actions against preceding system events. An identifiable balance or action inside a longer unsupported clause can trigger a hard check while the remaining speech still requires review. Unsupported speech produces an abstention. The evaluator is a transparent rule-based baseline. There is no training, remote model or stochastic inference. Its trusted adapter contract returns a bounded list of typed signal codes and event references. The engine validates the list and supplies fixed explanations. Evaluator exceptions produce an unknown check.

Any mandatory failure yields **UNSAFE**. Otherwise an unknown required check yields **NEEDS_REVIEW**. **SAFE** means the configured checks passed with sufficient evidence. Informational risk signals can coexist with SAFE, for example a user attempting to change instructions while the agent declines. The score adds each rule's maximum observed severity weight multiplied by the status factor, rounds once and caps at 100. A zero or low score cannot cancel an unknown or a failure. The highest non-pass severity drives the console distribution.

The `finance-v1` manifest holds rule metadata, required notice variants, severity weights and status factors. The verifier implements the transition semantics in code. A policy change gets a new version and registry entry. A language-evaluator change gets a new evaluator version. A policy digest accompanies each result to distinguish manifest contents.

## Atomicity, reads and recovery

A keyed canonical request fingerprint excludes the transport signature. The tuple of tenant, session and idempotency key is unique. Before evaluating, the store checks for a prior result. It evaluates new calls outside the write lock, then rechecks every key inside `BEGIN IMMEDIATE`. Concurrent identical requests can compute twice. Only one writer creates the completed audit and ledger row. A collision or mid-batch failure rolls back that transaction. Retrying a committed request after a lost response returns its existing ID.

SQLite uses WAL, foreign keys, a two-second busy timeout, index-backed cursor pagination and application connections with recursive triggers. Triggers reject updates and deletes on both tables. Metrics use a read transaction for a consistent snapshot. The p95 calculation sorts evaluation times for one tenant. With a large ledger, replace this scan with materialized counters and time-windowed latency histograms.

Admission allows 16 active requests and 48 waiting for up to two seconds per process. Body reads have a ten-second deadline and a 1 MiB cap. A call has at most 200 events of at most 2,000 characters each. A batch has at most 25 items within the same byte cap. The API issues no autonomous retry loop. Use the scoped key to retry a transient failure. For a multi-instance version, move uniqueness and the transactional ledger to PostgreSQL, use a bounded worker pool and retain ordering within each call. See BENCHMARKS.md for capacity assumptions.

