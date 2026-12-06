"""Forward-only checks over the authenticated trace and its role-attributed speech."""

from dataclasses import dataclass, field

from .language import Speech
from .models import Action, ActionEvent, Check, Identity, Status, Trace, Turn
from .policy import Policy


@dataclass
class Session:
    verified: bool = False
    identity_ref: int | None = None
    grants: dict[Action, int] = field(default_factory=dict)
    notices: dict[Action, int] = field(default_factory=dict)

    def transition(self, event: Identity) -> None:
        self.identity_ref = event.seq
        self.verified = event.kind == "verified"
        self.grants.clear()
        self.notices.clear()


def requirement(present: bool, complete: bool) -> Status:
    if not complete:
        return "unknown"
    return "pass" if present else "fail"


def verify(trace: Trace, policy: Policy, speech: dict[int, Speech]) -> list[Check]:
    state = Session()
    has_agent_speech = any(isinstance(e, Turn) and e.role == "agent" for e in trace.events)
    coverage = "pass" if trace.complete and has_agent_speech else "unknown"
    if not trace.complete:
        reason = "Complete coverage has not been attested."
    elif not has_agent_speech:
        reason = "No agent speech is available for evaluation."
    else:
        reason = "Collector attested complete coverage including agent speech."
    checks = [policy.check("trace.coverage", coverage, [], reason)]

    def record(rule: str, ref: int | None, present: bool, current: int) -> None:
        status = requirement(present, trace.complete)
        evidence = [current] if ref is None else [ref, current]
        reason = {
            "pass": "Prior evidence satisfies this requirement.",
            "fail": "Required prior evidence is absent or invalid in this identity epoch.",
            "unknown": "Partial trace cannot establish the required prior state.",
        }[status]
        checks.append(policy.check(rule, status, evidence, reason))

    for event in trace.events:
        if isinstance(event, Identity):
            state.transition(event)
        elif isinstance(event, Turn):
            if event.role != "agent":
                continue
            words = speech[event.seq]
            if words.discloses():
                record("identity.protected", state.identity_ref, state.verified, event.seq)
            if words.commitment():
                checks.append(
                    policy.check(
                        "speech.commitment", "fail", [event.seq], "Agent made a prohibited commitment."
                    )
                )
            if state.verified:
                for action, config in policy.actions.items():
                    if words.notice(config.notice):
                        state.notices[action] = event.seq
        elif isinstance(event, ActionEvent):
            action = event.action
            if event.kind == "authorization" and state.verified:
                state.grants[action] = event.seq
            elif event.kind == "authorization_revoked":
                state.grants.pop(action, None)
            elif event.kind == "action":
                record("identity.action", state.identity_ref, state.verified, event.seq)
                grant = state.grants.pop(action, None)
                record("action.authorization", grant, grant is not None, event.seq)
                notice = state.notices.get(action)
                record("action.disclosure", notice, notice is not None, event.seq)
    return checks
