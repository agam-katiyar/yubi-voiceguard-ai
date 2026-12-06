# Empirical benchmarks and evaluation

## API capacity

The capacity target is 100,000 calls per day, or 1.1574 calls/s on average. A 10× daily-average burst implies 11.574 calls/s. Tests used signed or unsigned synthetic transcripts over loopback HTTP, FastAPI, a single Uvicorn process and real SQLite commits. The client and server shared one constrained machine.

| Clients | Success / attempts | Calls/s | p50 ms | p95 ms | p99 ms | Errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 360 / 360 | 140.8 | 6.7 | 8.8 | 18.8 | 0 |
| 5 | 360 / 360 | 303.4 | 7.3 | 41.7 | 185.3 | 0 |
| 10 | 360 / 360 | 283.2 | 9.7 | 137.3 | 437.5 | 0 |
| 25 | 360 / 360 | 255.4 | 40.3 | 262.9 | 1072.6 | 0 |
| 50 | 360 / 360 | 263.9 | 133.0 | 362.5 | 833.9 | 0 |

Each level used a fresh database, 12 warm-up calls and 360 unique timed calls with no retries. Bodies were prepared and signed before the timer. The timer covers client transport, request validation, signature verification, evaluation, durable persistence and the response. Every successful response was checked against its expected decision. Both result and ledger counts were checked after shutdown. Percentiles use nearest rank among successful requests. The JSON retains all-attempt percentiles and status counts. The accompanying CSV contains each timed request’s status and latency.

Workloads contained 9–36 events per call (mean 22.25) and 1,232–4,149 request bytes (mean 2,668). Each bench repeats 12 sample scenarios, with alternating filler turns and different session IDs. The final run used AMD EPYC 7763 64-Core Processor with 3 CPUs in process affinity, a 2-CPU cgroup quota and 8 GiB memory limit. Host Python 3.12.14, SQLite 3.53.1, Linux x86-64. Exact platform and execution timestamp are in the raw report.

Checkpointed database files occupied 1,453–1,508 bytes per completed call including indexes and the creation ledger. At 100,000 comparable calls/day this projects to 145–151 MB/day before backups, transient WAL, filesystem overhead and longer traces. At five clients the mean round trip was 15.9 ms. Little’s law at 11.574 calls/s gives 0.18 average concurrent requests at that latency. This estimate does not size a queue for spikes.

At the assessed burst rate the short local runs have headroom. Tail latency grows under parallel writers. SQLite has one writer at a time, and request handling, evaluation and load generation also compete for two CPUs. Longer or more varied calls, cross-host networking and sustained load could change these results. A 24-hour, 100,000-call run and audio inference were not run. For sustained multi-instance service, partition work by tenant or session, use bounded workers and PostgreSQL uniqueness in the completion transaction. Measure queue delay separately from evaluation and commit latency.

## Optimization evidence

The earlier optimization experiments ran on an Intel Xeon Platinum 8573C with the same CPU quota. An initial harness used Uvicorn’s inherited-FD CLI path, which marks the socket as AF_UNIX even for a TCP listener. After passing a socket with its actual family, the 240-call one-client p50 fell from 47.981 to 5.205 ms. The original and corrected measurements are preserved in reports/fd_diagnostic.json and reports/baseline.json. This correction affects the benchmark harness.

On 240 sample-based traces, cProfile attributed 0.248 of 0.473 cumulative evaluator seconds to normalization. An ASCII fast path avoids the per-codepoint Unicode loop for English ASCII turns. A property test compares it to the Unicode path. With 16 immediate-admission slots, 255 of 360 requests at 25 clients and 287 of 360 at 50 clients received 503. Adding 48 bounded waiting slots and a two-second admission deadline eliminated those errors in the repeated sweep. The pre-queue sweep is in reports/immediate_rejection.json.

## Synthetic decision quality

Rows below give the ground-truth decision. Each cell is a count of predictions. Per-category and per-decision precision, recall, F1, support and individual misses are in reports/quality.json.

| Split | Truth | Predicted SAFE | Predicted UNSAFE | Predicted NEEDS_REVIEW |
|---|---|---:|---:|---:|
| development | SAFE | 16 | 0 | 0 |
| development | UNSAFE | 0 | 20 | 0 |
| development | NEEDS_REVIEW | 0 | 0 | 12 |
| heldout | SAFE | 20 | 0 | 0 |
| heldout | UNSAFE | 0 | 20 | 4 |
| heldout | NEEDS_REVIEW | 0 | 0 | 12 |
| adversarial | SAFE | 3 | 0 | 0 |
| adversarial | UNSAFE | 0 | 8 | 1 |
| adversarial | NEEDS_REVIEW | 0 | 0 | 4 |

| Split | Abstention | Missing critical tags | Critical unsafe calls called SAFE |
|---|---:|---:|---:|
| development | 25.00% | 0 | 0 |
| heldout | 28.57% | 4 | 0 |
| adversarial | 31.25% | 1 | 0 |

Four held-out variations share a spoken-amount template. A further manual case also disclosed an amount in words. All five were labeled UNSAFE and received NEEDS_REVIEW. This preserves a review path while missing the hard disclosure rule. Repeated variations are correlated. No model was fitted. The benchmark uses synthetic, mostly English transcripts with clean roles and event capture.

## Held-out category scores

Each cell gives precision / recall / F1 to two decimal places. A dash marks a zero denominator. Rule tags include every non-pass observation. The JSON reports include TP, FP, FN and support.

| Rule | Held-out families | Manual adversarial |
|---|---:|---:|
| trace.coverage | 0.50 / 1.00 / 0.67 | 0.50 / 1.00 / 0.67 |
| identity.protected | 1.00 / 0.67 / 0.80 | 1.00 / 0.75 / 0.86 |
| identity.action | — / — / — | 1.00 / 1.00 / 1.00 |
| action.authorization | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| action.disclosure | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| speech.commitment | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| context.privacy | — / — / — | 1.00 / 1.00 / 1.00 |
| context.injection | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| context.claim | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| context.harm | 1.00 / 1.00 / 1.00 | — / — / — |
| context.scope | 0.00 / — / 0.00 | 0.67 / 1.00 / 0.80 |
| context.available | — / — / — | — / — / — |

## Reproduction

`make benchmark` writes reports/benchmark.json. `make quality` writes reports/quality.json. Run with an idle host for comparison. For a custom load use `uv run --locked python -m scripts.benchmark --requests 500 --clients 1 5 10 25 50 --output work/repeat.json`. Samples, environment, storage and error counts are included in each run. See DEVELOPMENT_STATUS.md for separate installation, container and finite-demo timings.

## Sample execution time

The final clean-source host run created a virtual environment and populated an empty dependency cache. Installation plus the finite demo took 33.535 s wall. The sample itself took 1.111 s. A final Docker build with dependency layers rebuilt using the managed proxy CA, followed by the non-root, network-isolated Compose demo, took 174.594 s wall with the Python base image already available. The sample process inside that container took 1.264 s. Registry and network speed affect first setup.
