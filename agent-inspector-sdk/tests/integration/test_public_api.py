from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest

import agent_inspector_sdk as sdk


@pytest.fixture(autouse=True)
def reset_state() -> None:
    sdk.__dict__["_config"] = None
    sdk.__dict__["_decision_seq"] = 0


def test_configure_decision_flush_round_trip() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._flush.start_flush_engine",
    ), patch("agent_inspector_sdk._flush.enqueue") as enqueue, patch("agent_inspector_sdk._flush.flush"):
        sdk.configure(
            s3_bucket="bucket",
            org_id="org",
            team_id="team",
            agent_id="agent",
            env="dev",
        )
        span_id = sdk.decision(action="do-work")
        sdk.flush()

    uuid.UUID(span_id)
    enqueue.assert_called_once()


def test_dry_run_constructs_event_but_does_not_enqueue() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._s3.validate_connectivity",
        return_value=True,
    ), patch("agent_inspector_sdk._flush.enqueue") as enqueue:
        sdk.configure(
            s3_bucket="bucket",
            org_id="org",
            team_id="team",
            agent_id="agent",
            env="dev",
            dry_run=True,
        )
        span_id = sdk.decision(action="dry-run")

    uuid.UUID(span_id)
    enqueue.assert_not_called()


def test_flush_safe_when_empty() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._flush.start_flush_engine",
    ), patch("agent_inspector_sdk._flush.flush") as flush_impl:
        sdk.configure(
            s3_bucket="bucket",
            org_id="org",
            team_id="team",
            agent_id="agent",
            env="dev",
        )
        sdk.flush()
    flush_impl.assert_called_once()


def test_decision_seq_increments_per_call() -> None:
    with patch("agent_inspector_sdk._s3.init_s3_client"), patch(
        "agent_inspector_sdk._flush.start_flush_engine",
    ), patch("agent_inspector_sdk._flush.enqueue") as enqueue:
        sdk.configure(
            s3_bucket="bucket",
            org_id="org",
            team_id="team",
            agent_id="agent",
            env="dev",
        )
        sdk.decision(action="a")
        sdk.decision(action="b")

    first = enqueue.call_args_list[0].args[0]
    second = enqueue.call_args_list[1].args[0]
    assert first["decision_points"]["decision_seq"] == 1
    assert second["decision_points"]["decision_seq"] == 2
