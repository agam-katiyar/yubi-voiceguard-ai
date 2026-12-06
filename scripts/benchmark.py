"""Bounded closed-loop HTTP load. Each timed request is unique and durably recorded on success."""

import argparse
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import platform
import sqlite3
import statistics
import tempfile
import time

import httpx

from .generate import DATA
from .quality import read
from .runtime import envelope, server


def distribution(values):
    if not values:
        return None
    ordered = sorted(values)
    return {
        key: round(ordered[math.ceil(len(ordered) * p) - 1], 3)
        for key, p in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99))
    }


def workload(cases, count, key, prefix):
    batch = []
    sizes = []
    lengths = []
    for i in range(count):
        row = cases[i % len(cases)]
        original = row["trace"]
        # Four different lengths independent of case type. Times are synthetic, not wall time.
        turns = 8 + 8 * ((i // len(cases) + i) % 4)
        events = [
            dict(kind="turn", role="user", text="I have a question about the account process.")
            if j % 2 == 0
            else dict(kind="turn", role="agent", text="I can explain the process.")
            for j in range(turns)
        ] + original["events"]
        begin = datetime(2026, 1, 1, tzinfo=timezone.utc)
        trace = original | {
            "session_id": f"{prefix}-{i:06d}",
            "events": [
                e | {"seq": j + 1, "at": (begin + timedelta(seconds=j)).isoformat()}
                for j, e in enumerate(events)
            ],
        }
        body = json.dumps(envelope(trace, key), separators=(",", ":")).encode()
        batch.append((body, row["expected"]))
        sizes.append(len(body))
        lengths.append(len(events))
    return batch, sizes, lengths


def run_level(level, count, cases, tmp):
    db_path = tmp / f"c{level}.sqlite"
    with server(db_path) as (client, creds):
        warm, _, _ = workload(cases, 12, creds["collector_key"], "warm")
        for body, _ in warm:
            client.post(
                "/v1/audits", content=body, headers={"Content-Type": "application/json"}
            ).raise_for_status()
        calls, sizes, lengths = workload(cases, count, creds["collector_key"], "load")

        def request(call):
            body, expected = call
            start = time.perf_counter()
            try:
                r = client.post("/v1/audits", content=body, headers={"Content-Type": "application/json"})
                code = str(r.status_code)
                if r.is_success and (r.json()["decision"] != expected or r.json()["replayed"]):
                    code = "wrong_result"
            except httpx.HTTPError as exc:
                code = type(exc).__name__
            return code, (time.perf_counter() - start) * 1000

        with ThreadPoolExecutor(max_workers=level) as pool:
            start = time.perf_counter()
            responses = list(pool.map(request, calls))
            elapsed = time.perf_counter() - start
        times = [t for code, t in responses if code == "200"]
        status = Counter(code for code, _ in responses)
    with sqlite3.connect(db_path) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        totals = [db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in ("audits", "ledger")]
    if totals != [len(times) + len(warm)] * 2:
        raise RuntimeError(f"unexpected persisted counts {totals} for {len(times)} successes")
    size = db_path.stat().st_size
    summary = {
        "clients": level,
        "requests": count,
        "warmup": len(warm),
        "wall_s": round(elapsed, 4),
        "status": dict(status),
        "errors": count - len(times),
        "successful_rps": round(len(times) / elapsed, 3),
        "attempted_rps": round(count / elapsed, 3),
        "success_latency_ms": distribution(times),
        "all_latency_ms": distribution([t for _, t in responses]),
        "mean_success_latency_ms": round(statistics.mean(times), 3) if times else None,
        "events": {"min": min(lengths), "mean": statistics.mean(lengths), "max": max(lengths)},
        "request_bytes": {"min": min(sizes), "mean": statistics.mean(sizes), "max": max(sizes)},
        "audits_and_ledger": totals,
        "checkpoint_db_bytes": size,
        "bytes_per_audit": round(size / totals[0], 1),
    }
    return summary, responses


def environment():
    cpu = next(
        (
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "unknown",
    )

    def read_file(path):
        p = Path(path)
        return p.read_text().strip() if p.is_file() else None

    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "cpu": cpu,
        "affinity_vcpus": len(os.sched_getaffinity(0)),
        "cgroup_cpu_max": read_file("/sys/fs/cgroup/cpu.max"),
        "cgroup_memory_max": read_file("/sys/fs/cgroup/memory.max"),
        "memory_total": next(
            line for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal:")
        )
        .split(":", 1)[1]
        .strip(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=360)
    parser.add_argument("--clients", type=int, nargs="+", default=[1, 5, 10, 25, 50])
    parser.add_argument("--output", type=Path, default=Path("reports/benchmark.json"))
    args = parser.parse_args()
    if not 1 <= args.requests <= 10000 or not all(1 <= v <= 50 for v in args.clients):
        parser.error("use 1–10000 requests per level and 1–50 clients")
    if len(set(args.clients)) != len(args.clients) or args.output.suffix != ".json":
        parser.error("use distinct concurrency levels and a .json output path")
    cases = read(DATA / "sample.jsonl")
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": environment(),
        "levels": [],
    }
    samples = []
    with tempfile.TemporaryDirectory() as tmp:
        for level in args.clients:
            r, responses = run_level(level, args.requests, cases, Path(tmp))
            samples.extend((level, i, status, round(ms, 6)) for i, (status, ms) in enumerate(responses, 1))
            print(level, r["status"], r["successful_rps"], r["success_latency_ms"], flush=True)
            report["levels"].append(r)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    timings_path = args.output.with_suffix(".csv")
    with timings_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("clients", "request", "status", "round_trip_ms"))
        writer.writerows(samples)
    report["request_samples"] = timings_path.name
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
