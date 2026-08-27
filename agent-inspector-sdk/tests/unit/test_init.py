from __future__ import annotations

from unittest.mock import patch

from agent_inspector_sdk import configure, decision, flush
from agent_inspector_sdk import _config as config_module


def test_configure_stores_singleton() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._s3.validate_connectivity",
        return_value=True,
    ):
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
    assert current.org_id == "org"


def test_configure_starts_flush_engine_when_not_dry_run() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._flush.start_flush_engine"
    ) as start_flush_engine:
        configure(
            s3_bucket="bucket",
            org_id="org",
            team_id="team",
            agent_id="agent",
            env="dev",
            dry_run=False,
        )

    current = config_module.__dict__["_config"]
    assert current is not None
    start_flush_engine.assert_called_once_with(current)


def test_decision_and_flush_are_importable() -> None:
    assert callable(decision)
    assert callable(flush)
