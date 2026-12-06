"""Finite, real-HTTP sample and repeatable seed command."""

import argparse
import os
import tempfile
import time
from pathlib import Path
import httpx

from .generate import DATA
from .quality import read
from .runtime import envelope, server


def exercise(client, key):
    cases = read(DATA / "sample.jsonl")
    payload = {"items": [envelope(c["trace"], key) for c in cases]}
    response = client.post("/v1/audits/bulk", json=payload)
    response.raise_for_status()
    items = response.json()["items"]
    if len(items) != len(cases):
        raise RuntimeError("sample response length mismatch")
    for case, item in zip(cases, items, strict=True):
        if case["expected"] != item["decision"]:
            raise RuntimeError(f"{case['case_id']} expected {case['expected']}, got {item['decision']}")
        detail = client.get("/v1/audits/" + item["audit_id"])
        detail.raise_for_status()
        if detail.json()["ledger"]["event_type"] != "audit.completed":
            raise RuntimeError("missing audit completion")
    replay = client.post("/v1/audits/bulk", json=payload)
    replay.raise_for_status()
    if not all(x["replayed"] for x in replay.json()["items"]):
        raise RuntimeError("idempotency check failed")
    summary = client.get("/v1/summary")
    summary.raise_for_status()
    print(f"{len(cases)} sample outcomes and ledger records verified. Replays verified.")
    print(summary.json())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-live", action="store_true")
    options = parser.parse_args()
    start = time.monotonic()
    if options.seed_live:
        with httpx.Client(
            base_url=os.environ.get("VG_API_URL", "http://127.0.0.1:8765"),
            headers={"Authorization": "Bearer " + os.environ["VG_API_TOKEN"]},
            timeout=10,
            trust_env=False,
        ) as client:
            exercise(client, os.environ["VG_COLLECTOR_KEY"])
    else:
        with tempfile.TemporaryDirectory() as tmp, server(Path(tmp) / "demo.sqlite") as (client, creds):
            exercise(client, creds["collector_key"])
    print(f"Sample completed in {time.monotonic() - start:.3f} s")


if __name__ == "__main__":
    main()
