from __future__ import annotations

from dataclasses import dataclass


class ConfigError(ValueError):
    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(f"[{field}] {message}")


class InspectorWriteError(RuntimeError):
    """Raised when strict compliance mode cannot persist events."""


@dataclass(frozen=True)
class AgentConfig:
    s3_bucket: str
    org_id: str
    team_id: str
    agent_id: str
    env: str
    session_id: str
    compliance_mode: str = "best_effort"
    flush_interval_s: int = 5
    s3_key_prefix: str = "events"
    dry_run: bool = False
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        self._validate_required("s3_bucket", self.s3_bucket)
        self._validate_required("org_id", self.org_id)
        self._validate_required("team_id", self.team_id)
        self._validate_required("agent_id", self.agent_id)
        self._validate_required("env", self.env)
        self._validate_required("session_id", self.session_id)

        if self.env not in {"dev", "staging", "prod"}:
            raise ConfigError("env", "must be one of: dev, staging, prod")

        if self.compliance_mode not in {"best_effort", "strict"}:
            raise ConfigError("compliance_mode", "must be one of: best_effort, strict")

        if not isinstance(self.flush_interval_s, int):
            raise ConfigError("flush_interval_s", "must be an integer")
        if not 1 <= self.flush_interval_s <= 60:
            raise ConfigError("flush_interval_s", "must be in range [1, 60]")

    @staticmethod
    def _validate_required(field: str, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(field, "must be a non-empty string")
