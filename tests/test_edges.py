import pytest
from voiceguard.engine import evaluate
from test_contract import trace
from test_temporal import V, P
from conftest import signed


@pytest.mark.parametrize("change", ["backwards", "duplicate", "extra", "batch", "policy", "boolean"])
def test_malformed_requests(client, change):
    data = signed(trace(V, P))
    t = data["trace"]
    if change == "backwards":
        t["events"][1]["at"] = "2025-01-01T00:00:00Z"
    if change == "duplicate":
        t["events"][1]["seq"] = 1
    if change == "extra":
        t["events"][1]["admin"] = True
    if change == "policy":
        t["policy_version"] = "../../config"
    if change == "boolean":
        t["complete"] = "true"
    path = "/v1/audits"
    if change == "batch":
        path += "/bulk"
        data = {"items": [data] * 26}
    assert client.post(path, json=data).status_code == 422
    assert client.get("/v1/summary").json()["total"] == 0


def test_same_key_other_session_is_independent(client):
    first = client.post("/v1/audits", json=signed(trace(V))).json()
    other = client.post("/v1/audits", json=signed(trace(V, session_id="other"))).json()
    assert first["audit_id"] != other["audit_id"]


@pytest.mark.parametrize(
    "output", [None, {"decision": "SAFE"}, [{"kind": "bad", "seq": 1}], [{"kind": "claim", "seq": 199}]]
)
def test_malformed_adapter_never_grants_safe(output):
    class Invalid:
        version = "malformed-test"

        def assess(self, *args):
            return output

    result = evaluate(trace(("turn", "agent", "Good morning.")), Invalid())
    assert result.decision == "NEEDS_REVIEW"
    assert result.checks[-1].rule == "context.available"
