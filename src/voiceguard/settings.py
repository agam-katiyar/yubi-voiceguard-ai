import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, TypeAdapter, ValidationError
from typing import Annotated

from .models import Identifier, Model


class Tenant(Model):
    token: Annotated[str, Field(min_length=32, max_length=256, pattern=r"^[A-Za-z0-9_.-]+$")]
    collector_key: Annotated[str, Field(min_length=32, max_length=256, pattern=r"^[A-Za-z0-9_.-]+$")]


@dataclass(frozen=True)
class Settings:
    database: Path
    tenants: dict[str, Tenant]
    fingerprint_key: bytes
    capacity: int = 16

    @classmethod
    def from_env(cls):
        try:
            tenants = TypeAdapter(dict[Identifier, Tenant]).validate_json(os.environ["VG_TENANTS_JSON"])
        except ValidationError:
            raise ValueError("invalid tenant credentials configuration") from None
        key = os.environ["VG_FINGERPRINT_KEY"].encode()
        secrets_used = [v for t in tenants.values() for v in (t.token.encode(), t.collector_key.encode())] + [
            key
        ]
        if not tenants or len(key) < 32 or len(set(secrets_used)) != len(secrets_used):
            raise ValueError(
                "configure distinct tenant and fingerprint credentials of at least 32 characters"
            )
        return cls(Path(os.environ.get("VG_DATABASE", ".local/audit.sqlite")), tenants, key)

    @classmethod
    def demo_env(cls, database: Path):
        return {
            "VG_TENANTS_JSON": json.dumps(
                {"demo": {"token": secrets.token_hex(32), "collector_key": secrets.token_hex(32)}}
            ),
            "VG_FINGERPRINT_KEY": secrets.token_hex(32),
            "VG_DATABASE": str(database),
        }
