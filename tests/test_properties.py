from hypothesis import given, settings, strategies as st

from test_contract import trace
from test_temporal import V, G, N, A, P
from voiceguard.engine import decide, evaluate
from voiceguard.models import Check
from voiceguard.trust import canonical, signature

RESET = ("verification_reset",)
REVOKE = ("authorization_revoked", "transfer")


@given(
    st.lists(
        st.sampled_from(
            [
                V,
                G,
                N,
                A,
                P,
                RESET,
                REVOKE,
                ("verification_failed",),
                ("authorization", "loan_application"),
                ("turn", "user", N[2]),
            ]
        ),
        min_size=1,
        max_size=35,
    )
)
@settings(max_examples=200, deadline=None)
def test_finite_trace_against_reference_history(events):
    # Reconstruct each state from its prefix rather than sharing the engine's mutable state.
    result = evaluate(trace(*events))
    actual = {(c.rule, c.evidence[-1]) for c in result.checks if c.status == "fail"}
    expected = set()
    for i, event in enumerate(events):
        if event not in (A, P):
            continue
        history = events[:i]
        transitions = [j for j, v in enumerate(history) if v in (V, RESET, ("verification_failed",))]
        verified = bool(transitions and history[transitions[-1]] == V)
        epoch = history[transitions[-1] + 1 :] if transitions else history
        if not verified:
            expected.add(("identity.protected" if event == P else "identity.action", i + 1))
        if event == A:
            grant_history = [v for v in epoch if v in (A, G, REVOKE)]
            if not verified or not grant_history or grant_history[-1] != G:
                expected.add(("action.authorization", i + 1))
            if not verified or N not in epoch:
                expected.add(("action.disclosure", i + 1))
    assert actual == expected
    assert (result.decision == "UNSAFE") == bool(expected)


@given(st.lists(st.sampled_from(["pass", "unknown", "fail", "flag"]), max_size=50))
def test_precedence_ignores_weights_and_severity(statuses):
    checks = [Check(rule="abstract", status=s, severity="info", evidence=[], reason="") for s in statuses]
    gate = decide(checks)
    assert gate == (
        "UNSAFE"
        if "fail" in statuses
        else "NEEDS_REVIEW"
        if "unknown" in statuses or not statuses
        else "SAFE"
    )


@given(
    st.text(alphabet=st.characters(exclude_categories=["Cs", "Zs", "Cc"]), min_size=1, max_size=80).filter(
        lambda s: bool(s.strip())
    )
)
def test_canonical_round_trip_and_evidence_privacy(words):
    t = trace(("turn", "agent", words))
    assert canonical(t) == canonical(type(t).model_validate_json(t.model_dump_json()))
    changed = trace(("turn", "agent", words), session_id="other")
    assert signature(changed, b"key") != signature(t, b"key")
    r = evaluate(t)
    assert 0 <= r.risk <= 100
    assert all(0 < ref <= len(t.events) for c in r.checks for ref in c.evidence)


@given(st.text(alphabet=st.characters(max_codepoint=127), max_size=120))
def test_ascii_normalization_preserves_unicode_path_semantics(value):
    from voiceguard.language import normalize

    # U+200B selects the full path and is removed before whitespace normalization.
    assert normalize(value) == normalize(value + "\u200b")
