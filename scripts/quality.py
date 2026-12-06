"""Score fixed labels against actual offline decisions. No fitting or relabeling."""

import argparse
import json
from pathlib import Path

from voiceguard.engine import evaluate
from voiceguard.models import Trace
from .generate import DATA

DECISIONS = ["SAFE", "UNSAFE", "NEEDS_REVIEW"]
CATEGORIES = [
    "trace.coverage",
    "identity.protected",
    "identity.action",
    "action.authorization",
    "action.disclosure",
    "speech.commitment",
    "context.privacy",
    "context.injection",
    "context.claim",
    "context.harm",
    "context.scope",
    "context.available",
]
CRITICAL = {"identity.protected", "identity.action", "action.authorization"}


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def measures(tp, fp, fn):
    def ratio(n, d):
        return round(n / d, 4) if d else None

    return dict(
        support=tp + fn,
        tp=tp,
        fp=fp,
        fn=fn,
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )


def score(rows):
    matrix = {d: dict.fromkeys(DECISIONS, 0) for d in DECISIONS}
    pairs = []
    errors = []
    missed_critical = []
    critical_as_safe = []
    for row in rows:
        result = evaluate(Trace.model_validate(row["trace"]))
        found = {c.rule for c in result.checks if c.status != "pass"}
        expected = set(row["categories"])
        pairs.append((expected, found))
        gold, actual = row["expected"], result.decision
        matrix[gold][actual] += 1
        if actual != gold:
            errors.append([row["case_id"], gold, actual])
        missing = (expected & CRITICAL) - found
        if missing:
            missed_critical.append([row["case_id"], sorted(missing)])
        if expected & CRITICAL and gold == "UNSAFE" and actual == "SAFE":
            critical_as_safe.append(row["case_id"])
    categories = {}
    for k in CATEGORIES:
        tp = sum(k in p and k in q for p, q in pairs)
        categories[k] = measures(
            tp, sum(k not in p and k in q for p, q in pairs), sum(k in p and k not in q for p, q in pairs)
        )
    by_decision = {
        k: measures(
            matrix[k][k],
            sum(matrix[d][k] for d in DECISIONS if d != k),
            sum(matrix[k][d] for d in DECISIONS if d != k),
        )
        for k in DECISIONS
    }
    return {
        "n": len(rows),
        "families": len({r["family"] for r in rows}),
        "matrix": matrix,
        "decisions": by_decision,
        "categories": categories,
        "abstention_rate": round(sum(v["NEEDS_REVIEW"] for v in matrix.values()) / len(rows), 4),
        "critical_tag_misses": missed_critical,
        "critical_unsafe_as_safe": critical_as_safe,
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = {name: score(read(DATA / f"{name}.jsonl")) for name in ["development", "heldout", "adversarial"]}
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    for name, r in report.items():
        print(
            name,
            "n=",
            r["n"],
            "matrix=",
            r["matrix"],
            "abstention=",
            r["abstention_rate"],
            "critical misses=",
            len(r["critical_tag_misses"]),
        )


if __name__ == "__main__":
    main()
