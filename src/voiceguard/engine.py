"""Decision precedence and bounded, versioned triage scoring."""

from pydantic import TypeAdapter

from .context import ContextEvaluator, OfflineEvaluator, SIGNALS, Signal
from .language import Speech
from .models import Check, Decision, Evaluation, Identifier, Trace, Turn
from .policy import Policy, load_policy
from .temporal import verify


VERSION = TypeAdapter(Identifier)


def decide(checks: list[Check]) -> Decision:
    if any(check.status == "fail" for check in checks):
        return "UNSAFE"
    if not checks or any(check.status == "unknown" for check in checks):
        return "NEEDS_REVIEW"
    return "SAFE"


def evaluate(trace: Trace, evaluator: ContextEvaluator | None = None) -> Evaluation:
    policy: Policy = load_policy(trace.policy_version)
    adapter = OfflineEvaluator() if evaluator is None else evaluator
    words = {e.seq: Speech.parse(e.text) for e in trace.events if isinstance(e, Turn)}
    checks = verify(trace, policy, words)
    evaluator_version = "unavailable"
    try:
        evaluator_version = VERSION.validate_python(adapter.version, strict=True)
        signals = adapter.assess(trace, words, policy)
        if not isinstance(signals, list) or len(signals) > 6 * len(words):
            raise ValueError("invalid contextual signal collection")
        observations = []
        for item in signals:
            signal = Signal.model_validate(item)
            if signal.seq not in words:
                raise ValueError("signal references missing speech")
            speaker = trace.events[signal.seq - 1].role
            if signal.kind != "pii" and (signal.kind == "user_injection") != (speaker == "user"):
                raise ValueError("signal references an incompatible speaker")
            rule, status, reason = SIGNALS[signal.kind]
            observations.append(policy.check(rule, status, [signal.seq], reason))
        checks.extend(observations)
        checks.append(policy.check("context.available", "pass", [], "Context evaluator completed."))
    except Exception:
        # Never store third-party exception text, which may include the transcript.
        checks.append(
            policy.check(
                "context.available", "unknown", [], "Context evaluator failed validation or execution."
            )
        )
    # Count each rule once at its greatest observed contribution.
    contributions: dict[str, float] = {}
    for check in checks:
        weighted = policy.severity_weights[check.severity] * policy.status_factors[check.status]
        contributions[check.rule] = max(weighted, contributions.get(check.rule, 0))
    return Evaluation(
        decision=decide(checks),
        risk=min(100, round(sum(contributions.values()))),
        checks=checks,
        policy_version=policy.version,
        policy_digest=policy.digest,
        evaluator_version=evaluator_version,
    )
