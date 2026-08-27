"""
Runtime configuration for the dashboard backend.

Everything here comes from Lambda environment variables, which are set by the
SAM template (template.yaml) at deploy time from CloudFormation parameters.
This module has no dependency on the agent-inspector-external-api project -
it only needs to know the DynamoDB table *names*, which happen to follow the
same design documented in docs/dynamodb-ingestion-design.md.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    audit_trace_table_name: str
    agent_invocation_table_name: str
    decision_event_table_name: str
    governance_violation_table_name: str
    raw_event_bucket_name: str | None
    cors_allowed_origin: str
    aws_region: str

    @property
    def raw_event_lookup_enabled(self) -> bool:
        return bool(self.raw_event_bucket_name)


def load_settings() -> Settings:
    return Settings(
        audit_trace_table_name=_require("AUDIT_TRACE_TABLE_NAME"),
        agent_invocation_table_name=_require("AGENT_INVOCATION_TABLE_NAME"),
        decision_event_table_name=_require("DECISION_EVENT_TABLE_NAME"),
        governance_violation_table_name=_require("GOVERNANCE_VIOLATION_TABLE_NAME"),
        raw_event_bucket_name=os.environ.get("RAW_EVENT_BUCKET_NAME") or None,
        cors_allowed_origin=os.environ.get("CORS_ALLOWED_ORIGIN", "*"),
        aws_region=os.environ.get("AWS_REGION", "us-east-1"),
    )


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


settings = load_settings()
