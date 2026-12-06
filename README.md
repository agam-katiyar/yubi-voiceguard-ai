# VoiceGuard AI

VoiceGuard audits ordered transcripts from a synthetic financial-service voice agent. It checks what the agent said, which trusted events preceded an action, and whether the evidence supports a decision. Each completed audit includes a three-way verdict, a triage score and rule-level evidence. The default evaluator runs locally on CPU.

## Run the sample

Use Linux, Python 3.12, Make and uv. The verified host used Python 3.12.14 and uv 0.13.9. From this repository's root, run

```sh
make run
```

This installs the locked environment if necessary, starts a temporary HTTP server and SQLite database, submits 12 labeled calls, checks every verdict and creation record, replays the batch and exits. Expected sample counts are 4 safe, 5 unsafe and 3 needing review. First installation needs access to PyPI. An installed environment can run entirely offline with `uv run --offline --locked python -m scripts.demo`. Make uses a project-local uv cache by default. For direct uv commands in a read-only-home environment, first run `export UV_CACHE_DIR="$PWD/.local/uv-cache"`. The temporary sample ledger is discarded at exit.

Docker with Compose v2 and BuildKit supports the same finite run.

```sh
docker compose run --build --rm demo
```

On a managed network that requires a proxy CA, mount the host's combined CA bundle during installation. The secret is scoped to that build step.

```sh
docker build --secret id=pip_ca,src=/etc/ssl/certs/ca-certificates.crt -t voiceguard-ai:local .
docker compose run --rm --pull never demo
```

## Open the console

Run `make serve` in one terminal. In a second terminal run `make seed`, then `make dashboard`. The API binds to `127.0.0.1:8765` and the console to `127.0.0.1:8501`. The console reads the tenant's actual ledger. Select **Audit explorer** to filter, page through results, export a page and inspect event references. **Policy register** exposes the active rules and weights. Use **Refresh** to fetch new records.

![VoiceGuard console with synthetic audit counts, decision and severity distributions, and recent audits](docs/console.png)

The local launchers create owner-only credentials in `.local/config.json` and persist audits in `.local/audit.sqlite`. Seeding again reuses the original records, including their recorded evaluator version. Use a new idempotency key when commissioning a new evaluation after a policy or software change. For a separately managed service, provision the variables shown in `.env.example` and run `uv run --locked uvicorn voiceguard.api:create_app --factory --host 127.0.0.1 --port 8765 --no-access-log`. The local launchers manage their own credentials.

## Submit and inspect an audit

With the local API running, this example submits an unsigned partial transcript and reads the stored evidence. The result is **NEEDS_REVIEW** because complete coverage is unknown.

```sh
uv run --locked python - <<'PY'
import json
from pathlib import Path
import httpx

config = json.loads(Path(".local/config.json").read_text())
token = json.loads(config["VG_TENANTS_JSON"])["demo"]["token"]
trace = {"tenant_id":"demo", "session_id":"example-01", "agent_id":"desk-01",
         "idempotency_key":"first", "policy_version":"finance-v1",
         "events":[{"seq":1, "at":"2026-01-01T10:00:00Z", "kind":"turn",
                    "role":"agent", "text":"Hello."}]}
with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False,
                  headers={"Authorization":"Bearer " + token}) as client:
    submitted = client.post("/v1/audits", json={"trace":trace})
    submitted.raise_for_status()
    print(client.get("/v1/audits/" + submitted.json()["audit_id"]).json())
PY
```

For a trusted integration, the collector validates upstream sources, constructs the full trace and signs it with `voiceguard.trust.signature`. The public encoder in `scripts/runtime.py` demonstrates this boundary. The HTTP caller sends `{"trace": ..., "signature": ...}`. Bulk accepts `{"items": [envelopes...]}` and commits all items together.

| Endpoint | Operation |
|---|---|
| `GET /health` | Database readiness, public |
| `POST /v1/audits`, `POST /v1/audits/bulk` | Submit a trace or up to 25 traces |
| `GET /v1/audits` | Newest first, optional decision filter, limit 1–100, exclusive before cursor |
| `GET /v1/audits/{audit_id}` | Decision, fixed explanations, sequence references, digest and creation event |
| `GET /v1/policies` | Versioned manifest, risk weights and digest |
| `GET /v1/metrics`, `GET /v1/summary` | Counts and nearest-rank p95 evaluator latency |
| `GET /v1/export` | CSV for the same pagination and decision filters, X-Next-Before response header |
| `GET /docs`, `GET /openapi.json` | Interactive request schemas and machine-readable contract |

A replay returns the original ID with `replayed=true`. A changed canonical request at the same scoped key returns 409. Missing bearer credentials return 401, mismatched tenant or signature returns 403, and invalid shape, order or policy returns 422. Oversized bodies return 413. Admission or storage contention can return 503.

## Reproduce the checks

```sh
make test
make lint
make dataset
make quality
make benchmark
```

The generator defaults to seed 1701. The quality command evaluates the fixed corpora and writes per-decision and per-category metrics. The benchmark sends unique signed or partial transcripts through a real loopback HTTP server and verifies persisted row counts. Both commands write JSON reports in `reports/`. The benchmark also writes a CSV with every timed request’s status and round-trip latency.

## Engineering records

- [Architecture, algorithms and technical defense](ARCHITECTURE.md)
- [Trust model, redaction, retention and production controls](SECURITY.md)
- [Measured throughput, latency, storage and classification quality](BENCHMARKS.md)
- [Dataset construction and labels](datasets/README.md)
- [Development and validation history](DEVELOPMENT_STATUS.md)
- [Independent engineering review and regression cases](REVIEW.md)
- [AI-generated defects and verified corrections](AI_ASSISTANCE_LOG.md)
- [Challenge submission draft](SUBMISSION.md)

The policy is demonstrative. Decision quality depends on accurate speaker attribution, capture completeness and supported English expressions. Spoken-number disclosures and unfamiliar paraphrases can require human review. Audio transcription, an external LLM and a production identity provider are outside this implementation.

