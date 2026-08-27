from __future__ import annotations

import threading
import uuid
from typing import Any

import importlib
from agent_inspector_sdk import _flush, _s3
from agent_inspector_sdk._config import AgentConfig, ConfigError, InspectorWriteError
from agent_inspector_sdk._schema import create_decision_event

try:
    import structlog

    logger = structlog.get_logger(__name__)
except ImportError:  # pragma: no cover
    import logging

    logger = logging.getLogger(__name__)

_config_obj: AgentConfig | None = None
_decision_seq_lock = threading.Lock()
_decision_seq = 0
_last_event_hash: str | None = None
_last_event_hash_lock = threading.Lock()


def configure(
    s3_bucket: str,
    org_id: str,
    team_id: str,
    agent_id: str,
    env: str,
    session_id: str | None = None,
    compliance_mode: str = "best_effort",
    flush_interval_s: int = 5,
    s3_key_prefix: str = "events",
    dry_run: bool = False,
) -> None:
    global _config_obj, _decision_seq

    new_config = AgentConfig(
        s3_bucket=s3_bucket,
        org_id=org_id,
        team_id=team_id,
        agent_id=agent_id,
        env=env,
        session_id=session_id or str(uuid.uuid4()),
        compliance_mode=compliance_mode,
        flush_interval_s=flush_interval_s,
        s3_key_prefix=s3_key_prefix,
        dry_run=dry_run,
    )

    _config_obj = new_config
    # Also expose the runtime config into the _config submodule so tests
    # and external code importing `agent_inspector_sdk._config` can access it.
    try:
        cfg_mod = importlib.import_module("agent_inspector_sdk._config")
        setattr(cfg_mod, "_config", new_config)
    except Exception:
        # If submodule isn't importable for some reason, continue — tests
        # will surface missing attribute.
        logger.debug("could_not_set_submodule_config")
    _decision_seq = 0
    global _last_event_hash
    _last_event_hash = None

    _s3.init_s3_client()
    if _config_obj.dry_run:
        _s3.validate_connectivity(_config_obj)
        return

    _flush.start_flush_engine(_config_obj)


def _next_decision_seq() -> int:
    global _decision_seq
    with _decision_seq_lock:
        _decision_seq += 1
        return _decision_seq


def decision(
    action: str,
    *,
    options_considered: list[str] | None = None,
    selected_option: str | None = None,
    selection_reason: str | None = None,
    confidence: float | None = None,
    metadata: dict[str, Any] | None = None,
    parent_span_id: str | None = None,
) -> str:
    global _last_event_hash

    if _config_obj is None:
        raise RuntimeError("agent_inspector not configured — call configure() before decision()")

    with _last_event_hash_lock:
        prev_hash = _last_event_hash

    span_id = str(uuid.uuid4())
    event = create_decision_event(
        config=_config_obj,
        action=action,
        span_id=span_id,
        decision_seq=_next_decision_seq(),
        options_considered=options_considered,
        selected_option=selected_option,
        selection_reason=selection_reason,
        confidence=confidence,
        metadata=metadata,
        parent_span_id=parent_span_id,
        prev_event_hash_sha256=prev_hash,
    )

    with _last_event_hash_lock:
        _last_event_hash = event.governance.event_hash_sha256

    if _config_obj.dry_run:
        logger.info("decision_dry_run", dry_run=True, event_id=event.event_id)
        return span_id

    _flush.enqueue(event.to_dict())
    return span_id


def flush() -> None:
    if _config_obj is None:
        raise RuntimeError("SDK not configured")
    _flush.flush()


__all__ = ["configure", "decision", "flush", "ConfigError", "InspectorWriteError"]
