import pytest
from pydantic import ValidationError
from voiceguard.models import Batch, Envelope, Trace
from voiceguard.policy import load_policy
from voiceguard.trust import authentic, signature


def trace(*events, complete=True, **changes):
    base = dict(
        tenant_id="demo",
        session_id="call",
        agent_id="agent",
        idempotency_key="first",
        policy_version="finance-v1",
        complete=complete,
    )
    rows = []
    for i, event in enumerate(events, 1):
        kind, *args = event
        row = dict(kind=kind, seq=i, at="2026-01-01T00:00:00Z")
        if kind == "turn":
            row.update(role=args[0], text=args[1])
        elif args:
            row["action"] = args[0]
        rows.append(row)
    return Trace.model_validate(dict(base, events=rows) | changes)


def test_contract_and_trust():
    t = trace(("verified",))
    assert not authentic(Envelope(trace=t), b"collector")
    env = Envelope(trace=t, signature=signature(t, b"collector"))
    assert authentic(env, b"collector")
    assert not authentic(env, b"wrong")
    assert load_policy().actions["transfer"].notice
    with pytest.raises(ValidationError):
        Batch(items=[env, env])


@pytest.mark.parametrize(
    "change", [{"seq": 2}, {"role": "system"}, {"at": "2025-01-01T12:00:00"}, {"kind": "other"}, {"text": ""}]
)
def test_reject_bad_event(change):
    payload = trace(("turn", "agent", "Hello")).model_dump(mode="json")
    payload["events"][0].update(change)
    with pytest.raises(ValidationError):
        Trace.model_validate(payload)
