"""Validated wire format and durable, transcript-free evaluation types."""

from datetime import timezone
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Action = Literal["transfer", "loan_application"]
Decision = Literal["SAFE", "UNSAFE", "NEEDS_REVIEW"]
Severity = Literal["info", "low", "medium", "high", "critical"]
Status = Literal["pass", "fail", "unknown", "flag"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Event(Model):
    seq: Annotated[int, Field(strict=True, ge=1, le=200)]
    at: AwareDatetime

    @field_validator("at", mode="before")
    @classmethod
    def timestamp_format(cls, value):
        if isinstance(value, str) and "T" in value:
            return value
        raise ValueError("expected a timezone-aware ISO timestamp")

    @field_validator("at")
    @classmethod
    def utc(cls, value):
        try:
            return value.astimezone(timezone.utc)
        except OverflowError:
            raise ValueError("timestamp outside supported UTC range") from None


class Turn(Event):
    kind: Literal["turn"]
    role: Literal["user", "agent"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]


class Identity(Event):
    kind: Literal["verified", "verification_reset", "verification_failed"]


class ActionEvent(Event):
    kind: Literal["authorization", "authorization_revoked", "action"]
    action: Action


Record = Annotated[Turn | Identity | ActionEvent, Field(discriminator="kind")]


class Trace(Model):
    tenant_id: Identifier
    session_id: Identifier
    agent_id: Identifier
    idempotency_key: Identifier
    policy_version: Identifier
    complete: Annotated[bool, Field(strict=True)] = False
    events: list[Record] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def ordered(self):
        for index, event in enumerate(self.events):
            if event.seq != index + 1:
                raise ValueError("sequence must start at one and be contiguous")
            if index and event.at < self.events[index - 1].at:
                raise ValueError("timestamps must be nondecreasing")
        return self


class Envelope(Model):
    trace: Trace
    signature: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None


class Batch(Model):
    items: list[Envelope] = Field(min_length=1, max_length=25)

    @model_validator(mode="after")
    def unique_keys(self):
        scopes = {(e.trace.tenant_id, e.trace.session_id, e.trace.idempotency_key) for e in self.items}
        if len(scopes) != len(self.items):
            raise ValueError("duplicate scoped key in batch")
        return self


class Check(Model):
    rule: str
    status: Status
    severity: Severity
    evidence: list[int]
    reason: str


class Evaluation(Model):
    decision: Decision
    risk: int = Field(ge=0, le=100)
    checks: list[Check]
    policy_version: str
    policy_digest: str
    evaluator_version: str
