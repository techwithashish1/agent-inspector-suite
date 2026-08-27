from __future__ import annotations

import uuid

import pytest

from agent_inspector_sdk import configure
from agent_inspector_sdk import _config as config_module
from agent_inspector_sdk._config import AgentConfig, ConfigError


def _valid_config_kwargs() -> dict[str, object]:
    return {
        "s3_bucket": "bucket",
        "org_id": "org",
        "team_id": "team",
        "agent_id": "agent",
        "env": "dev",
        "session_id": "session",
    }


def test_required_fields_validation() -> None:
    required_fields = ["s3_bucket", "org_id", "team_id", "agent_id", "env", "session_id"]
    for field_name in required_fields:
        kwargs = _valid_config_kwargs()
        kwargs[field_name] = ""
        with pytest.raises(ConfigError) as exc_info:
            AgentConfig(**kwargs)
        assert field_name in str(exc_info.value)


@pytest.mark.parametrize("env", ["dev", "staging", "prod"])
def test_valid_env_values(env: str) -> None:
    kwargs = _valid_config_kwargs()
    kwargs["env"] = env
    config = AgentConfig(**kwargs)
    assert config.env == env


def test_invalid_env_raises_config_error_with_field_name() -> None:
    kwargs = _valid_config_kwargs()
    kwargs["env"] = "qa"
    with pytest.raises(ConfigError) as exc_info:
        AgentConfig(**kwargs)
    assert "env" in str(exc_info.value)


def test_compliance_mode_default() -> None:
    kwargs = _valid_config_kwargs()
    kwargs.pop("session_id")
    kwargs["session_id"] = "s"
    config = AgentConfig(**kwargs)
    assert config.compliance_mode == "best_effort"


def test_session_id_auto_generation() -> None:
    configure(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent",
        env="dev",
        dry_run=True,
    )
    current = config_module.__dict__["_config"]
    assert current is not None
    uuid.UUID(current.session_id)


def test_session_id_override() -> None:
    configure(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent",
        env="dev",
        session_id="my-session-123",
        dry_run=True,
    )
    current = config_module.__dict__["_config"]
    assert current is not None
    assert current.session_id == "my-session-123"


@pytest.mark.parametrize("value", [1, 60])
def test_flush_interval_bounds_valid(value: int) -> None:
    kwargs = _valid_config_kwargs()
    kwargs["flush_interval_s"] = value
    config = AgentConfig(**kwargs)
    assert config.flush_interval_s == value


@pytest.mark.parametrize("value", [0, 61])
def test_flush_interval_bounds_invalid(value: int) -> None:
    kwargs = _valid_config_kwargs()
    kwargs["flush_interval_s"] = value
    with pytest.raises(ConfigError) as exc_info:
        AgentConfig(**kwargs)
    assert "flush_interval_s" in str(exc_info.value)


def test_reconfigure_replaces_singleton() -> None:
    configure(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent-a",
        env="dev",
        dry_run=True,
    )
    first = config_module.__dict__["_config"]

    configure(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent-b",
        env="prod",
        dry_run=True,
    )
    second = config_module.__dict__["_config"]

    assert first is not None and second is not None
    assert first is not second
    assert second.agent_id == "agent-b"
    assert second.env == "prod"
