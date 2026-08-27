from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from agent_inspector_sdk._config import AgentConfig, InspectorWriteError
from agent_inspector_sdk import _s3


def _cfg(mode: str = "best_effort") -> AgentConfig:
    return AgentConfig(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent",
        env="prod",
        session_id="session",
        compliance_mode=mode,
    )


def _event(event_id: str = "evt-1") -> dict[str, object]:
    return {
        "event_id": event_id,
        "event_time_utc": "2026-05-08T12:00:00.000Z",
        "action": "a",
    }


def _retryable_client_error() -> ClientError:
    return ClientError(
        error_response={"Error": {"Code": "ServiceUnavailable", "Message": "down"}},
        operation_name="PutObject",
    )


def test_build_s3_key_format() -> None:
    key = _s3._build_s3_key(_cfg(), _event("evt_01"))
    assert key == "events/org/prod/2026/05/08/agent/evt_01.json"


def test_put_object_uses_kms_encryption() -> None:
    client = Mock()
    _s3._s3_client = client
    _s3.write_batch(_cfg(), [_event()])
    kwargs = client.put_object.call_args.kwargs
    assert kwargs["ServerSideEncryption"] == "aws:kms"


def test_retry_attempts_three_times_then_buffers_best_effort(tmp_path: Path) -> None:
    client = Mock()
    client.put_object.side_effect = _retryable_client_error()
    _s3._s3_client = client

    with patch("agent_inspector_sdk._s3.tempfile.gettempdir", return_value=str(tmp_path)), patch(
        "agent_inspector_sdk._s3.time.sleep",
    ):
        _s3.write_batch(_cfg("best_effort"), [_event("evt-buffer")])

    assert client.put_object.call_count == 3
    buffered = tmp_path / "agent_inspector" / "org" / "agent" / "evt-buffer.json"
    assert buffered.exists()


def test_strict_mode_raises_after_retry_exhausted() -> None:
    client = Mock()
    client.put_object.side_effect = _retryable_client_error()
    _s3._s3_client = client

    with patch("agent_inspector_sdk._s3.time.sleep"):
        with pytest.raises(InspectorWriteError):
            _s3.write_batch(_cfg("strict"), [_event("evt-strict")])


def test_flush_tmp_buffer_retries_tmp_events_before_new_events(tmp_path: Path) -> None:
    cfg = _cfg("best_effort")
    tmp_dir = tmp_path / "agent_inspector" / "org" / "agent"
    tmp_dir.mkdir(parents=True)
    (tmp_dir / "evt-001.json").write_text(json.dumps(_event("evt-001")), encoding="utf-8")

    with patch("agent_inspector_sdk._s3.tempfile.gettempdir", return_value=str(tmp_path)), patch(
        "agent_inspector_sdk._s3.write_batch",
    ) as write_batch:
        _s3.flush_tmp_buffer(cfg)

    write_batch.assert_called_once()
    assert not (tmp_dir / "evt-001.json").exists()


def test_tmp_overflow_evicts_oldest(tmp_path: Path) -> None:
    cfg = _cfg("best_effort")
    with patch("agent_inspector_sdk._s3.tempfile.gettempdir", return_value=str(tmp_path)):
        for i in range(100):
            _s3._write_to_tmp(cfg, _event(f"evt-{i:03d}"))
        _s3._write_to_tmp(cfg, _event("evt-999"))

        files = sorted((tmp_path / "agent_inspector" / "org" / "agent").glob("*.json"))
        assert len(files) == 100
        assert files[0].name != "evt-000.json"
