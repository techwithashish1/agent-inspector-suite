"""
Agent Inspector Dashboard API - FastAPI app, packaged as a single Lambda
behind API Gateway via Mangum (see template.yaml, Handler:
dashboard_api.main.handler).

Independent of agent-inspector-external-api: it reads the same DynamoDB
tables (by name, passed in as deploy-time parameters) but is its own SAM
stack, own Lambda, own API Gateway, and own API key. Nothing here imports
from or depends on the sibling project.

For local development: `uvicorn dashboard_api.main:app --reload` with the
required env vars set (see README.md) and AWS credentials that can read the
target DynamoDB tables.
"""

from __future__ import annotations

import logging

from botocore.exceptions import ClientError
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum

from .config import settings
from .routers import flow, invocations, traces, violations

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("dashboard_api")

app = FastAPI(
    title="Agent Inspector Dashboard API",
    description="Backend for the Agent Inspector dashboard UI: org/team/trace/session lookups "
    "and the single-click end-to-end flow view, backed directly by DynamoDB.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_allowed_origin],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Content-Type", "x-api-key"],
)

app.include_router(traces.router)
app.include_router(flow.router)
app.include_router(invocations.router)
app.include_router(violations.router)

if settings.raw_event_lookup_enabled:
    from .routers import raw

    app.include_router(raw.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.exception_handler(ClientError)
def handle_client_error(_: Request, exc: ClientError):
    logger.exception("AWS ClientError while handling request")
    return JSONResponse(
        status_code=502,
        content={"error_code": "UPSTREAM_ERROR", "message": str(exc)},
    )


handler = Mangum(app)
