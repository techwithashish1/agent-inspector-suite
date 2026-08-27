from __future__ import annotations

import atexit
import queue
import threading
import time
from typing import Any

from agent_inspector_sdk._config import AgentConfig, InspectorWriteError
from agent_inspector_sdk import _s3

try:
    import structlog

    logger = structlog.get_logger(__name__)
except ImportError:  # pragma: no cover
    import logging

    logger = logging.getLogger(__name__)

_queue: queue.Queue[dict[str, Any]] | None = None
_flush_thread: threading.Thread | None = None
_active_config: AgentConfig | None = None
_engine_running = False
_accepting_events = True
_atexit_registered = False


def start_flush_engine(config: AgentConfig) -> None:
    global _queue, _flush_thread, _active_config, _engine_running, _atexit_registered, _accepting_events

    _active_config = config
    _accepting_events = True

    if config.dry_run:
        return

    if _queue is None:
        _queue = queue.Queue(maxsize=1000)

    if _flush_thread is None or not _flush_thread.is_alive():
        _engine_running = True
        _flush_thread = threading.Thread(
            target=_flush_loop,
            args=(config,),
            name="ai-inspector-flush",
            daemon=True,
        )
        _flush_thread.start()

    if not _atexit_registered:
        atexit.register(flush)
        _atexit_registered = True


def _flush_loop(config: AgentConfig) -> None:
    global _engine_running
    while _engine_running:
        time.sleep(config.flush_interval_s)
        try:
            _flush_batch(config)
        except InspectorWriteError:
            _engine_running = False
            logger.error("flush_engine_stopped", reason="strict_mode_write_error")
            return


def _drain_queue() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if _queue is None:
        return items

    while True:
        try:
            items.append(_queue.get_nowait())
        except queue.Empty:
            break
    return items


def _flush_batch(config: AgentConfig | None = None) -> None:
    cfg = config or _active_config
    if cfg is None:
        return

    _s3.flush_tmp_buffer(cfg)
    events = _drain_queue()
    if not events:
        return
    _s3.write_batch(cfg, events)


def enqueue(event_dict: dict[str, Any]) -> None:
    global _accepting_events
    if not _accepting_events:
        return
    if _queue is None:
        return
    try:
        _queue.put_nowait(event_dict)
    except queue.Full:
        try:
            _queue.get_nowait()
        except queue.Empty:
            pass
        try:
            _queue.put_nowait(event_dict)
        except queue.Full:
            pass
        logger.warning("flush_queue_full", events_dropped=1)


def flush() -> None:
    if _active_config is None:
        return
    _s3.flush_tmp_buffer(_active_config)
    events = _drain_queue()
    if not events:
        return
    _s3.write_batch(_active_config, events)


def stop_accepting_events() -> None:
    global _accepting_events
    _accepting_events = False
