from __future__ import annotations

import queue
from unittest.mock import patch

from agent_inspector_sdk._config import AgentConfig
from agent_inspector_sdk import _flush


def _cfg(dry_run: bool = False) -> AgentConfig:
    return AgentConfig(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent",
        env="dev",
        session_id="session",
        flush_interval_s=1,
        dry_run=dry_run,
    )


def test_queue_created_after_start_flush_engine() -> None:
    _flush._queue = None
    _flush._flush_thread = None
    with patch("agent_inspector_sdk._flush.atexit.register"):
        _flush.start_flush_engine(_cfg())
    assert _flush._queue is not None


def test_enqueue_non_blocking_when_queue_has_space() -> None:
    _flush._queue = queue.Queue(maxsize=2)
    _flush.enqueue({"event_id": "e1"})
    assert _flush._queue.qsize() == 1


def test_enqueue_drops_oldest_when_full() -> None:
    _flush._queue = queue.Queue(maxsize=1)
    _flush._queue.put_nowait({"event_id": "old"})
    _flush.enqueue({"event_id": "new"})
    current = _flush._queue.get_nowait()
    assert current["event_id"] == "new"


def test_flush_drains_queue_synchronously() -> None:
    _flush._active_config = _cfg()
    _flush._queue = queue.Queue(maxsize=10)
    _flush._queue.put_nowait({"event_id": "e1", "event_time_utc": "2026-05-08T00:00:00.000Z"})
    with patch("agent_inspector_sdk._flush._s3.flush_tmp_buffer"), patch(
        "agent_inspector_sdk._flush._s3.write_batch",
    ) as write_batch:
        _flush.flush()
    write_batch.assert_called_once()
    assert _flush._queue.qsize() == 0
