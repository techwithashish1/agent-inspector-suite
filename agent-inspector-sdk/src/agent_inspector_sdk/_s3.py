from __future__ import annotations

import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from agent_inspector_sdk._config import AgentConfig, InspectorWriteError

try:
    import structlog

    logger = structlog.get_logger(__name__)
except ImportError:  # pragma: no cover
    import logging

    logger = logging.getLogger(__name__)

_s3_client: Any | None = None
_RETRYABLE_CODES = {
    "RequestTimeout",
    "ServiceUnavailable",
    "ThrottlingException",
    "SlowDown",
    "InternalError",
}
_BACKOFF_S = (0.1, 0.2, 0.4)
_TMP_BUFFER_LIMIT = 100


def init_s3_client() -> None:
    global _s3_client
    if _s3_client is None:
        try:
            _s3_client = boto3.client("s3")
        except Exception as exc:  # defensive: avoid raising ProfileNotFound during tests
            logger.warning("init_s3_client_failed", error=str(exc))
            _s3_client = None


def validate_connectivity(config: AgentConfig) -> bool:
    # Attempt to initialize client but treat failures as non-fatal for dry-run checks.
    try:
        init_s3_client()
    except Exception:
        # init_s3_client is defensive and should not raise, but guard here anyway.
        logger.warning("validate_connectivity_init_failed")

    if _s3_client is None:
        logger.warning("dry_run_s3_connectivity", bucket=config.s3_bucket, status="no_client")
        return False

    try:
        _s3_client.head_bucket(Bucket=config.s3_bucket)
        logger.info("dry_run_s3_connectivity", bucket=config.s3_bucket, status="ok")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "dry_run_s3_connectivity",
            bucket=config.s3_bucket,
            status="failed",
            error=str(exc),
        )
        return False


def _build_s3_key(config: AgentConfig, event_dict: dict[str, Any]) -> str:
    event_time_utc = event_dict["event_time_utc"]
    dt = datetime.fromisoformat(event_time_utc.replace("Z", "+00:00"))
    return (
        f"{config.s3_key_prefix}/{config.org_id}/{config.env}/"
        f"{dt.year:04d}/{dt.month:02d}/{dt.day:02d}/{config.agent_id}/{event_dict['event_id']}.json"
    )


def _tmp_dir(config: AgentConfig) -> Path:
    return Path(tempfile.gettempdir()) / "agent_inspector" / config.org_id / config.agent_id


def _read_tmp_event_files(config: AgentConfig) -> list[Path]:
    directory = _tmp_dir(config)
    if not directory.exists():
        return []
    return sorted(p for p in directory.glob("*.json") if p.is_file())


def _evict_oldest_tmp(config: AgentConfig) -> None:
    files = _read_tmp_event_files(config)
    if len(files) < _TMP_BUFFER_LIMIT:
        return
    oldest = files[0]
    oldest.unlink(missing_ok=True)
    logger.warning("tmp_buffer_evict", path=str(oldest), events_dropped=1)


def _write_to_tmp(config: AgentConfig, event_dict: dict[str, Any]) -> None:
    directory = _tmp_dir(config)
    os.makedirs(directory, exist_ok=True)
    _evict_oldest_tmp(config)
    destination = directory / f"{event_dict['event_id']}.json"
    destination.write_text(json.dumps(event_dict, separators=(",", ":")), encoding="utf-8")


def _delete_tmp_event(config: AgentConfig, event_id: str) -> None:
    (_tmp_dir(config) / f"{event_id}.json").unlink(missing_ok=True)


def _put_with_retry(config: AgentConfig, key: str, body: bytes) -> None:
    init_s3_client()
    assert _s3_client is not None
    attempts = len(_BACKOFF_S)
    for attempt in range(attempts):
        try:
            _s3_client.put_object(
                Bucket=config.s3_bucket,
                Key=key,
                Body=body,
                ContentType="application/json",
                ServerSideEncryption="aws:kms",
            )
            return
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            retryable = code in _RETRYABLE_CODES and attempt < attempts - 1
            if retryable:
                time.sleep(_BACKOFF_S[attempt])
                continue
            raise


def write_batch(config: AgentConfig, events: list[dict[str, Any]]) -> None:
    for event in events:
        key = _build_s3_key(config, event)
        body = json.dumps(event, separators=(",", ":")).encode("utf-8")
        try:
            _put_with_retry(config, key, body)
        except ClientError as exc:
            if config.compliance_mode == "strict":
                raise InspectorWriteError(f"strict mode S3 write failed: {exc}") from exc
            _write_to_tmp(config, event)
            logger.warning("s3_write_failed_buffered", event_id=event.get("event_id"), error=str(exc))


def flush_tmp_buffer(config: AgentConfig) -> None:
    files = _read_tmp_event_files(config)
    for file_path in files:
        try:
            event = json.loads(file_path.read_text(encoding="utf-8"))
            write_batch(config, [event])
            _delete_tmp_event(config, event["event_id"])
        except InspectorWriteError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("tmp_retry_failed", path=str(file_path), error=str(exc))
