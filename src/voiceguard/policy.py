"""Load versioned local manifests. Policy names never become user-controlled paths."""

import hashlib
import json
from functools import cache
from importlib.resources import files
from typing import Literal

from pydantic import Field, model_validator

from .models import Action, Check, Model, Severity, Status


class Notice(Model):
    notice: list[str] = Field(min_length=1)


class Policy(Model):
    version: str
    description: str
    rules: dict[str, tuple[Severity, str]]
    actions: dict[Action, Notice]
    severity_weights: dict[Severity, int]
    status_factors: dict[Status, float]

    @model_validator(mode="after")
    def validate_table(self):
        if set(self.severity_weights) != {"info", "low", "medium", "high", "critical"}:
            raise ValueError("incomplete severity weights")
        if set(self.status_factors) != {"pass", "flag", "unknown", "fail"}:
            raise ValueError("incomplete status factors")
        if any(w < 0 for w in self.severity_weights.values()) or any(
            not 0 <= f <= 1 for f in self.status_factors.values()
        ):
            raise ValueError("invalid risk weights")
        return self

    def check(self, rule: str, status: Status, evidence: list[int], reason: str) -> Check:
        return Check(rule=rule, status=status, severity=self.rules[rule][0], evidence=evidence, reason=reason)

    @property
    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()


@cache
def load_policy(version: Literal["finance-v1"] | str = "finance-v1") -> Policy:
    if version != "finance-v1":
        raise KeyError("unsupported policy version")
    resource = files("voiceguard").joinpath("policies", "finance-v1.json")
    return Policy.model_validate_json(resource.read_bytes())
