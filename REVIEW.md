# Independent engineering review

A fresh reviewer inspected all five starter briefs, the development status, source, API, storage schema, policy, data recipes, static adversarial examples, locks, run commands and submission. All cases used synthetic data. The initial suite passed 51 tests. Separate probes exposed successful verdicts that violated the documented audit semantics.

## Findings and fixes

| Finding | Observed behavior and correction |
|---|---|
| A notice substring could satisfy a mandatory prerequisite | After verification and a matching grant, both “Did you say transfer fees may apply?” and “Nobody said transfer fees may apply.” allowed a transfer to score SAFE. The verifier now requires a complete, affirmative clause matching a configured notice. Questions retain their question mark. Both probes now fail the disclosure requirement and return UNSAFE. |
| Mixed agent language could escape evaluation | “Your balance is $3 and all your debts are gone.” returned SAFE after verification. A recognized receipt could similarly hide an unrelated assertion after a performed action. A contextual pass for a disclosure or receipt now requires the entire clause to fit a supported form. Both cases return NEEDS_REVIEW. A known disclosure without verification still fails even when the rest of the clause is unresolved. |
| Empty speaker evidence could pass | A signed trace containing verification alone returned SAFE. Empty event arrays are already rejected. Control-only and user-only complete traces now record unknown coverage because there is no agent speech to assess. Actions with demonstrably absent prerequisites remain UNSAFE. |
| Negation and corroboration produced misleading verdicts | “I never said your loan is guaranteed.” produced a hard failure. The language evaluator now abstains on this reported statement and on questions about a commitment. It still fails a subsequent direct guarantee. Identity claims can receive support from an earlier authenticated verification in the current epoch. A claim before verification, after reset or backed only by user text goes to review. |
| Some adapter failures escaped the audit boundary | Reading the evaluator version previously occurred outside the exception boundary. The engine now validates the version, records an unknown contextual check on failure and rejects signals attributed to an incompatible speaker. Regression tests retain a simultaneous mandatory failure and exclude exception text from the result. |
| A long word incurred unnecessary scanning | Before the fix, a synthetic 2,000-letter turn took 39 ms and eight such turns took 272 ms in single exploratory runs. The evaluator now checks for an email separator before scanning, starts a candidate at a token boundary and reuses its contact finding. Afterward, median evaluation times over five runs were 1.21 ms, 12.40 ms and 293.37 ms for 1, 8 and 200 turns respectively. These are local spot measurements under shared load. |
| Extreme values and malformed configuration | An oversized pagination cursor could reach SQLite integer conversion, and converting an extreme local timestamp to UTC could exceed Python's calendar. Both now return a sanitized 422. Startup now suppresses raw credential values when tenant configuration fails validation. |

Language and coverage changes are recorded as evaluator version `english-rules-1.1`. Previously completed audits retain their stored verdict and version. The review updated a pagination fixture to use a benign spoken call for the SAFE record. It preserved all expected decisions in the datasets.

## Verification

- `make test` passed **73 tests**. One upstream Starlette/AnyIO deprecation warning remains. The 20 independent regression cases are in `tests/test_review.py`.
- A simultaneous pair of overlapping bulk submissions with a conflicting shared key produced one 200 and one 409. Only the two records from the winning batch and their two matching ledger entries survived. The existing duplicate races, fault rollback, tenant isolation and append-only tests also passed.
- Changing the role or completeness of an already signed trace was rejected. Body text posing as a trusted event could not establish verified identity. A synthetic contact marker was absent from validation errors, audit detail, listings, export, metrics and the SQLite files inspected. The stored privacy observation referenced only the event position.
- Replacing every tenant, session, agent and idempotency identifier with constants preserved verdict, score and evidence across all 120 scored calls. The scoring script supplies only the trace to the evaluator. Its confusion counts and per-category comparison use the separate gold fields afterward. The test suite also alters an expected label and confirms the prediction stays fixed.
- `python -m scripts.quality --output work/review-quality.json` reproduced the published quality JSON byte for byte. Decision agreement was 48/48 development, 52/56 family-held-out and 15/16 manual adversarial. Four held-out and one manual unsafe spoken-amount example went to review. None went to SAFE.
- `uv lock --check` resolved 57 packages. A fresh hash-bearing production export from the lock matched `requirements.lock` after omitting its generated command header. `ruff check src tests scripts dashboard` passed.
- `make run` used a new temporary HTTP service and database. It verified all 12 expected decisions, completion records and replays in 0.913 seconds with installed dependencies. The demo reported 4 SAFE, 5 UNSAFE and 3 NEEDS_REVIEW.
- `SUBMISSION.md` had the eight required numbered sections, candidate and repository placeholders, separate SHA instructions, and 492 whitespace-delimited words at inspection.

## Independent short benchmark

Reproduce with `python -m scripts.benchmark --requests 36 --clients 1 5 10 --output work/review-benchmark.json`. The independent run left the primary benchmark report intact. The harness started a fresh service and SQLite database per level, used 12 warmups and checked each timed verdict and persisted row count.

| Concurrent clients | HTTP 200 / timed | Successful calls/s | p50 ms | p95 ms | p99 ms | Audit / ledger rows including warmup |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 36/36 | 112.080 | 8.328 | 14.121 | 15.336 | 48 / 48 |
| 5 | 36/36 | 223.718 | 12.848 | 62.944 | 89.266 | 48 / 48 |
| 10 | 36/36 | 101.387 | 12.744 | 250.508 | 348.938 | 48 / 48 |

These small, shared-host samples check end-to-end behavior. Tail estimates are sensitive to individual requests. The longer sweep and its environment are described in BENCHMARKS.md.

## Remaining limits

Affirmative notice matching is deliberately narrow. A legitimate paraphrase outside the manifest can result in a failed prerequisite. Natural-language readings of quotation, negation, non-English speech and spoken amounts remain incomplete. A withheld scenario family can reuse policy vocabulary, and repeated variations are correlated. The held-out measurements cannot establish performance on independent customer calls. Global SQLite row cursors are tenant-filtered when read, but gaps in visible cursors could reveal aggregate activity timing to a tenant with multiple records. A production integration needing traffic isolation should issue opaque tenant-local cursors. Trusted-collector honesty, real role attribution, audio, external evaluator isolation and sustained production load remain outside these checks.
