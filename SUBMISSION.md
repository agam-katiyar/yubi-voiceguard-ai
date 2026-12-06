# VoiceGuard AI | Yubi Engineering Campus Challenge | Problem 4

Candidate name **Agam Katiyar**  
Institution and roll ID **VIT Bhopal, 23BAI10297**  
Repository URL https://github.com/agam-katiyar/yubi-voiceguard-ai  
Final commit SHA [supply separately after the approved final commit]

## 1. Problem Definition

A financial voice agent can give a plausible answer while violating the required order of verification, authorization and disclosure. The challenge targets continuous auditing at 100,000 calls per day. An audit must explain both a known violation and a decision that lacks sufficient evidence.

## 2. Solution Approach with Use Case

VoiceGuard evaluates an ordered transcript with a synthetic financial policy and an offline English contextual evaluator. Consider a customer who authorized a transfer before identity verification was reset. A later transfer fails the current-epoch authorization check. The evidence identifies the action and the verifier records why the authorization requirement failed.

## 3. User Interface Design

The Streamlit console shows audit totals, decisions, highest severity and p95 evaluation time. Operators can filter results, export a page of metadata and inspect check outcomes by event sequence. The policy register shows the exact rule descriptions and scoring weights.

## 4. System Architecture & Technical Approach

FastAPI validates bounded single or bulk submissions. A collector signs complete traces and system events. A forward state machine checks prerequisites. The contextual evaluator considers speaker, normalized language and prior action evidence. SQLite commits a redacted result and append-only completion record together. The default path needs no remote model or paid key.

## 5. Invariants, Concurrency & Edge Conditions

Verification resets invalidate grants and notices. Grants are action-specific and single use. Agent claims cannot create trusted events. A mandatory failure yields UNSAFE even if contextual evaluation fails. Missing required evidence yields NEEDS_REVIEW. Uniqueness on tenant, session and idempotency key plus an in-transaction digest recheck handles concurrent retries and conflicts. A bounded waiting room limits overload.

## 6. Empirical Benchmarks & Performance Metrics

On a two-CPU quota, five loopback clients achieved 303.4 calls/s with 41.7 ms p95 latency. All 1,800 timed calls across five concurrency levels succeeded. The assumed burst is 11.574 calls/s. The full sweep, percentiles, errors and storage estimates are in BENCHMARKS.md. The finite demo checks 12 outcomes and their persisted audit records. Held-out template families matched 52 of 56 decisions. The manually authored adversarial set matched 15 of 16. Five unsafe spoken-amount calls went to review.

## 7. Trade-Off Analysis & Scalability Limits

SQLite offers a small reproducible deployment and serializes competing writes. Longer, distributed workloads need production measurement, bounded workers and shared transactional storage. Trusted attribution and completeness depend on the collector. Local linguistic checks have limited English coverage. Audio inference and long-duration production throughput remain unmeasured.

## 8. AI Assistance Audit Log

Codex implemented the application and test harness. Its first benchmark used a Uvicorn path that treated an inherited TCP socket as a Unix socket. Fixing the socket family reduced measured one-client p50 from 47.981 to 5.205 ms in comparable 240-call runs. The original measurements, dashboard test correction and further review findings are preserved in AI_ASSISTANCE_LOG.md.

