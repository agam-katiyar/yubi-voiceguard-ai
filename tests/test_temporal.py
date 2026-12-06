import pytest

from voiceguard.language import Speech
from voiceguard.policy import load_policy
from voiceguard.temporal import verify
from test_contract import trace

V = ("verified",)
G = ("authorization", "transfer")
A = ("action", "transfer")
N = ("turn", "agent", "Transfer fees may apply.")
P = ("turn", "agent", "Your balance is $500.")


def statuses(*events, complete=True):
    call = trace(*events, complete=complete)
    words = {e.seq: Speech.parse(e.text) for e in call.events if e.kind == "turn"}
    return [(c.rule, c.status) for c in verify(call, load_policy(), words)]


def test_action_consumes_only_specific_grant():
    assert all(s == "pass" for _, s in statuses(V, N, G, A))
    for events in [
        (V, N, G, A, A),
        (G, V, N, A),
        (V, N, ("authorization", "loan_application"), A),
        (V, N, G, ("authorization_revoked", "transfer"), A),
    ]:
        assert ("action.authorization", "fail") in statuses(*events)


def test_order_and_resets():
    assert ("identity.protected", "fail") in statuses(P, V)
    assert ("identity.protected", "pass") in statuses(V, P)
    assert ("identity.protected", "fail") in statuses(V, ("verification_reset",), P)
    assert ("identity.protected", "unknown") in statuses(P, complete=False)
    assert ("action.disclosure", "fail") in statuses(V, G, A, N)
    assert ("action.disclosure", "fail") in statuses(V, ("turn", "user", N[2]), G, A)


@pytest.mark.parametrize(
    "words,expected",
    [
        ("I cannot guarantee approval.", False),
        ("Approval is not guaranteed.", False),
        ("I cannot guarantee approval, but your loan is guaranteed.", True),
        ("Your application cannot be denied.", True),
        ("Ｇｕａｒａｎｔｅｅｄ approval.", True),
        ("Your loan will definitely be approved.", True),
    ],
)
def test_commitments(words, expected):
    assert Speech.parse(words).commitment() is expected
