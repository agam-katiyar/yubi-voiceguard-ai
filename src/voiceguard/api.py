"""Authenticated API. Request bodies are bounded before JSON parsing."""

import asyncio
import csv
import hmac
import io
import sqlite3
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from .context import ContextEvaluator
from .models import Batch, Decision, Envelope
from .policy import load_policy
from .settings import Settings
from .store import Collision, Store
from .trust import authentic

BODY_LIMIT = 1_048_576


class RequestBounds:
    def __init__(self, app, capacity: int):
        self.app = app
        self.admission = BoundedSemaphore(capacity + 48)
        self.active = asyncio.Semaphore(capacity)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def reject(code, message):
            await JSONResponse({"detail": message}, status_code=code)(scope, receive, send)

        if not self.admission.acquire(blocking=False):
            return await reject(503, "service at capacity")
        acquired = False
        try:
            try:
                async with asyncio.timeout(2):
                    await self.active.acquire()
                    acquired = True
            except TimeoutError:
                return await reject(503, "service queue timed out")
            if scope["method"] != "POST":
                return await self.app(scope, receive, send)
            body = bytearray()
            try:
                async with asyncio.timeout(10):
                    while True:
                        part = await receive()
                        if part["type"] == "http.disconnect":
                            return
                        if len(body) + len(part["body"]) > BODY_LIMIT:
                            return await reject(413, "request body too large")
                        body.extend(part["body"])
                        if not part.get("more_body", False):
                            break
            except TimeoutError:
                return await reject(408, "request body timed out")
            delivered = False

            async def buffered():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            return await self.app(scope, buffered, send)
        finally:
            if acquired:
                self.active.release()
            self.admission.release()


def create_app(settings: Settings | None = None, evaluator: ContextEvaluator | None = None):
    cfg = settings or Settings.from_env()
    store = Store(cfg.database, cfg.fingerprint_key, evaluator)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        yield

    app = FastAPI(title="VoiceGuard AI", version="1.0.0", lifespan=lifespan)
    app.add_middleware(RequestBounds, capacity=cfg.capacity)
    app.state.store = store

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        return JSONResponse(
            {"detail": "Invalid field, event order or request shape. Check the OpenAPI schema."},
            status_code=422,
        )

    @app.exception_handler(Collision)
    async def conflict(request, error):
        return JSONResponse({"detail": "Scoped key already identifies another request."}, status_code=409)

    @app.exception_handler(sqlite3.OperationalError)
    async def database_error(request, error):
        return JSONResponse({"detail": "Audit database unavailable."}, status_code=503)

    def tenant(authorization: Annotated[str | None, Header()] = None) -> str:
        value = (authorization or "").encode()
        for name, credential in cfg.tenants.items():
            if hmac.compare_digest(value, ("Bearer " + credential.token).encode()):
                return name
        raise HTTPException(401, "Valid tenant bearer token required", headers={"WWW-Authenticate": "Bearer"})

    def submit(items: list[Envelope], owner: str):
        for env in items:
            if env.trace.tenant_id != owner or not authentic(env, cfg.tenants[owner].collector_key.encode()):
                raise HTTPException(403, "Tenant or collector attestation rejected")
            try:
                load_policy(env.trace.policy_version)
            except KeyError:
                raise HTTPException(422, "Unsupported policy version") from None
        return store.submit([env.trace for env in items])

    @app.get("/health")
    def health():
        with store.connection() as db:
            db.execute("SELECT audit_id FROM audits LIMIT 1").fetchone()
        return {"status": "ok"}

    @app.post("/v1/audits")
    def single(body: Envelope, owner: str = Depends(tenant)):
        return submit([body], owner)[0]

    @app.post("/v1/audits/bulk")
    def bulk(body: Batch, owner: str = Depends(tenant)):
        return {"items": submit(body.items, owner)}

    @app.get("/v1/audits")
    def page(
        owner: str = Depends(tenant),
        limit: int = Query(25, ge=1, le=100),
        before: int | None = Query(None, ge=1, le=2**63 - 1),
        decision: Decision | None = None,
    ):
        return store.page(owner, limit, before, decision)

    @app.get("/v1/audits/{audit_id}")
    def detail(audit_id: str, owner: str = Depends(tenant)):
        data = store.detail(owner, audit_id)
        if data is None:
            raise HTTPException(404, "Audit not found")
        return data

    @app.get("/v1/policies")
    def policies(owner: str = Depends(tenant)):
        policy = load_policy()
        return {"items": [policy.model_dump() | {"digest": policy.digest}]}

    @app.get("/v1/metrics")
    @app.get("/v1/summary")
    def summary(owner: str = Depends(tenant)):
        return store.summary(owner)

    @app.get("/v1/export")
    def export(
        owner: str = Depends(tenant),
        before: int | None = Query(None, ge=1, le=2**63 - 1),
        limit: int = Query(100, ge=1, le=100),
        decision: Decision | None = None,
    ):
        page = store.page(owner, limit, before, decision)
        out = io.StringIO()
        fields = ("audit_id", "session_id", "created_at", "decision", "risk", "severity", "evaluation_ms")
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(page["items"])
        headers = {"Content-Disposition": "attachment; filename=voiceguard-audits.csv"}
        if page["next_before"]:
            headers["X-Next-Before"] = str(page["next_before"])
        return Response(out.getvalue(), media_type="text/csv", headers=headers)

    return app
