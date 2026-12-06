"""Separate collector attestations, storage fingerprints and bearer authentication."""

import hashlib
import hmac
import json

from .models import Envelope, Trace


def canonical(trace: Trace) -> bytes:
    return json.dumps(
        trace.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def signature(trace: Trace, secret: bytes) -> str:
    return hmac.new(secret, b"collector-v1\x00" + canonical(trace), hashlib.sha256).hexdigest()


def fingerprint(trace: Trace, secret: bytes) -> str:
    return hmac.new(secret, b"request-v1\x00" + canonical(trace), hashlib.sha256).hexdigest()


def authentic(envelope: Envelope, secret: bytes) -> bool:
    trace = envelope.trace
    if envelope.signature is None:
        return not trace.complete and all(e.kind == "turn" for e in trace.events)
    return hmac.compare_digest(envelope.signature, signature(trace, secret))
