from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import sqlite3
import pytest

from conftest import signed
from test_contract import trace
from test_temporal import V, P


def test_lifecycle(client, settings):
    call = trace(V, P)
    body = signed(call)

    def submit():
        return client.post("/v1/audits", json=body).json()

    audit = submit()
    assert audit["decision"] == "SAFE" and not audit["replayed"]
    assert submit() == audit | {"replayed": True}
    detail = client.get("/v1/audits/" + audit["audit_id"]).json()
    assert detail["ledger"]["event_type"] == "audit.completed"
    assert detail["evaluation"]["checks"][1]["evidence"] == [1, 2]
    assert client.get("/v1/metrics").json()["total"] == 1
    assert client.get("/v1/export").text.count(audit["audit_id"]) == 1
    assert client.get("/v1/policies").json()["items"][0]["digest"] == detail["evaluation"]["policy_digest"]
    assert client.get("/health").status_code == 200
    with sqlite3.connect(settings.database) as db:
        for table in ("audits", "ledger"):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(f"DELETE FROM {table}")
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(f"UPDATE {table} SET created_at='yesterday'")


def test_auth_and_privacy(client, settings):
    body = signed(trace(("turn", "agent", "My reference is privacy-sentinel-88221@example.test.")))
    audit = client.post("/v1/audits", json=body).json()
    other = {"Authorization": "Bearer " + "c" * 32}
    assert client.post("/v1/audits", json=body, headers=other).status_code == 403
    assert client.get("/v1/audits/" + audit["audit_id"], headers=other).status_code == 404
    assert client.get("/v1/metrics", headers=other).json()["total"] == 0
    assert client.get("/v1/audits", headers={"Authorization": "bad"}).status_code == 401
    body["trace"]["events"][0]["role"] = "privacy-sentinel-as-role"
    err = client.post("/v1/audits", json=body)
    assert err.status_code == 422 and "sentinel" not in err.text
    assert "sentinel" not in client.get("/v1/audits/" + audit["audit_id"]).text
    for path in settings.database.parent.glob("audit.sqlite*"):
        assert b"privacy-sentinel" not in path.read_bytes()


def test_trust_and_partial(client):
    payload = signed(trace(V, P))
    assert client.post("/v1/audits", json={"trace": payload["trace"]}).status_code == 403
    payload["trace"]["events"][1]["text"] = "changed after signing"
    assert client.post("/v1/audits", json=payload).status_code == 403
    partial = trace(P, complete=False)
    res = client.post("/v1/audits", json={"trace": partial.model_dump(mode="json")})
    assert res.json()["decision"] == "NEEDS_REVIEW"
    wrong = signed(trace(V, policy_version="missing"))
    assert client.post("/v1/audits", json=wrong).status_code == 422


def test_atomic_collision_and_pagination(client):
    first = signed(trace(V, ("turn", "agent", "Hello.")))
    assert client.post("/v1/audits", json=first).status_code == 200
    another = signed(trace(P, idempotency_key="another"))
    clash = signed(trace(P))
    assert client.post("/v1/audits/bulk", json={"items": [another, clash]}).status_code == 409
    assert client.get("/v1/summary").json()["total"] == 1
    assert client.post("/v1/audits/bulk", json={"items": [first, another]}).status_code == 200
    page = client.get("/v1/audits?limit=1").json()
    tail = client.get("/v1/audits", params={"before": page["next_before"]}).json()
    assert len(tail["items"]) == 1 and tail["items"][0]["decision"] == "SAFE"
    assert tail["next_before"] is None
    assert len(client.get("/v1/audits?decision=UNSAFE").json()["items"]) == 1


@pytest.mark.parametrize("conflicting", [False, True])
def test_duplicate_race(client, settings, conflicting):
    count = 8
    barrier = Barrier(count)

    def run(i):
        body = signed(trace(P if conflicting and i % 2 else V))
        barrier.wait(timeout=5)
        r = client.post("/v1/audits", json=body)
        return r.status_code, r.json()

    with ThreadPoolExecutor(count) as pool:
        results = list(pool.map(run, range(count)))
    ok = [r for c, r in results if c == 200]
    assert len(ok) == (4 if conflicting else 8)
    assert sum(not r["replayed"] for r in ok) == 1
    assert all(c in {200, 409} for c, _ in results)
    with sqlite3.connect(settings.database) as db:
        assert [db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("audits", "ledger")] == [1, 1]


def test_mid_transaction_failure_rolls_back(client, settings):
    with sqlite3.connect(settings.database) as db:
        db.execute("""CREATE TRIGGER simulate_disk BEFORE INSERT ON ledger BEGIN
                    SELECT RAISE(ABORT,'test fault'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        client.post("/v1/audits", json=signed(trace(V)))
    assert client.get("/v1/metrics").json()["total"] == 0


def test_large_body(client):
    assert client.post("/v1/audits", content=b"x" * 1048577).status_code == 413
