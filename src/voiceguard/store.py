"""Append-only SQLite ledger. Compute outside the write lock, recheck inside it."""

import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .context import ContextEvaluator
from .engine import evaluate
from .models import Decision, Trace
from .trust import fingerprint

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
  cursor INTEGER PRIMARY KEY, audit_id TEXT NOT NULL UNIQUE, tenant_id TEXT NOT NULL,
  session_id TEXT NOT NULL, agent_id TEXT NOT NULL, idempotency_key TEXT NOT NULL,
  fingerprint TEXT NOT NULL, created_at TEXT NOT NULL, trace_start TEXT NOT NULL, trace_end TEXT NOT NULL,
  event_count INTEGER NOT NULL, evaluation_ms REAL NOT NULL,
  decision TEXT NOT NULL CHECK(decision IN ('SAFE','UNSAFE','NEEDS_REVIEW')), risk INTEGER NOT NULL,
  severity TEXT NOT NULL, policy_version TEXT NOT NULL, evaluator_version TEXT NOT NULL,
  evaluation TEXT NOT NULL, UNIQUE(tenant_id, session_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS by_tenant ON audits(tenant_id, cursor DESC);
CREATE INDEX IF NOT EXISTS by_decision ON audits(tenant_id, decision, cursor DESC);
CREATE TABLE IF NOT EXISTS ledger (
  audit_id TEXT PRIMARY KEY REFERENCES audits(audit_id), created_at TEXT NOT NULL,
  event_type TEXT NOT NULL CHECK(event_type='audit.completed'), fingerprint TEXT NOT NULL
);
"""
PUBLIC = (
    "cursor,audit_id,session_id,agent_id,created_at,trace_start,trace_end,event_count,"
    "evaluation_ms,decision,risk,severity,policy_version,evaluator_version"
)
RANK = ["info", "low", "medium", "high", "critical"]


class Collision(Exception):
    """A scoped key has already been used with a different canonical request."""


class Store:
    def __init__(self, path: Path, fingerprint_key: bytes, evaluator: ContextEvaluator | None = None):
        self.path = path
        self.key = fingerprint_key
        self.evaluator = evaluator

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=2, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA recursive_triggers=ON")
            yield db
        finally:
            db.close()

    def initialize(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            for table in ("audits", "ledger"):
                for operation in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation}
                        BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'immutable record'); END""")

    @staticmethod
    def _lookup(db, trace, digest):
        row = db.execute(
            "SELECT audit_id,fingerprint FROM audits WHERE tenant_id=? AND session_id=? "
            "AND idempotency_key=?",
            (trace.tenant_id, trace.session_id, trace.idempotency_key),
        ).fetchone()
        if row and row["fingerprint"] != digest:
            raise Collision()
        return row["audit_id"] if row else None

    def submit(self, traces: list[Trace]) -> list[dict]:
        pending = []
        with self.connection() as db:
            for trace in traces:
                digest = fingerprint(trace, self.key)
                existing = self._lookup(db, trace, digest)
                if existing:
                    pending.append((trace, digest, None))
                    continue
                start = time.perf_counter()
                result = evaluate(trace, self.evaluator)
                elapsed = (time.perf_counter() - start) * 1000
                severity = max(
                    (c.severity for c in result.checks if c.status != "pass"), key=RANK.index, default="info"
                )
                pending.append((trace, digest, (result, elapsed, severity)))
            db.execute("BEGIN IMMEDIATE")
            responses = []
            try:
                for trace, digest, prepared in pending:
                    audit_id = self._lookup(db, trace, digest)
                    replayed = audit_id is not None
                    if not replayed:
                        result, elapsed, severity = prepared
                        audit_id = uuid4().hex
                        now = datetime.now(timezone.utc).isoformat()
                        db.execute(
                            """INSERT INTO audits
                            (audit_id,tenant_id,session_id,agent_id,idempotency_key,fingerprint,created_at,
                             trace_start,trace_end,event_count,evaluation_ms,decision,risk,severity,
                             policy_version,evaluator_version,evaluation)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (
                                audit_id,
                                trace.tenant_id,
                                trace.session_id,
                                trace.agent_id,
                                trace.idempotency_key,
                                digest,
                                now,
                                trace.events[0].at.isoformat(),
                                trace.events[-1].at.isoformat(),
                                len(trace.events),
                                elapsed,
                                result.decision,
                                result.risk,
                                severity,
                                result.policy_version,
                                result.evaluator_version,
                                result.model_dump_json(),
                            ),
                        )
                        db.execute(
                            "INSERT INTO ledger VALUES (?,?,?,?)", (audit_id, now, "audit.completed", digest)
                        )
                    responses.append(dict(audit_id=audit_id, replayed=replayed))
                db.commit()
            except BaseException:
                db.rollback()
                raise
            for response in responses:
                row = db.execute(
                    "SELECT decision,risk FROM audits WHERE audit_id=?", (response["audit_id"],)
                ).fetchone()
                response.update(dict(row))
        return responses

    def detail(self, tenant: str, audit_id: str):
        with self.connection() as db:
            row = db.execute(
                f"SELECT {PUBLIC},evaluation,fingerprint FROM audits WHERE tenant_id=? AND audit_id=?",
                (tenant, audit_id),
            ).fetchone()
            if row is None:
                return None
            data = dict(row)
            data["evaluation"] = json.loads(data["evaluation"])
            data["ledger"] = dict(
                db.execute(
                    "SELECT event_type,created_at FROM ledger WHERE audit_id=?", (audit_id,)
                ).fetchone()
            )
            return data

    def page(self, tenant: str, limit: int, before: int | None, decision: Decision | None):
        where = ["tenant_id=?"]
        params: list = [tenant]
        if before is not None:
            where.append("cursor<?")
            params.append(before)
        if decision:
            where.append("decision=?")
            params.append(decision)
        with self.connection() as db:
            rows = db.execute(
                f"SELECT {PUBLIC} FROM audits WHERE {' AND '.join(where)} ORDER BY cursor DESC LIMIT ?",
                (*params, limit + 1),
            ).fetchall()
        return {
            "items": [dict(r) for r in rows[:limit]],
            "next_before": rows[limit - 1]["cursor"] if len(rows) > limit else None,
        }

    def summary(self, tenant: str):
        with self.connection() as db:
            db.execute("BEGIN")

            def counts(column):
                rows = db.execute(
                    f"SELECT {column},count(*) FROM audits WHERE tenant_id=? GROUP BY {column}", (tenant,)
                )
                return dict(rows.fetchall())

            decisions = counts("decision")
            total = sum(decisions.values())
            percentile = None
            if total:
                offset = (95 * total + 99) // 100 - 1
                percentile = db.execute(
                    "SELECT evaluation_ms FROM audits WHERE tenant_id=? ORDER BY evaluation_ms LIMIT 1 OFFSET ?",
                    (tenant, offset),
                ).fetchone()[0]
            return {
                "total": total,
                "decisions": decisions,
                "severities": counts("severity"),
                "p95_evaluation_ms": percentile,
            }
