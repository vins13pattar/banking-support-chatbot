"""Audit service for logging sensitive actions."""

import logging
from typing import Any

from sqlmodel import Session

from src.database import engine
from src.models.audit_event import AuditEvent
from src.security.data_protection import redact_sensitive_data

logger = logging.getLogger(__name__)


class AuditPersistenceError(RuntimeError):
    """A mandatory audit record could not be persisted."""


def log_audit_event(
    thread_id: str,
    actor_type: str,
    actor_id: str,
    event_type: str,
    event_payload: dict[str, Any],
    tenant_id: str = "legacy",
) -> None:
    """Log an immutable audit event for sensitive operations.

    Sensitive callers must fail closed when durable audit evidence is
    unavailable, so persistence failures are logged and then raised.
    """
    try:
        with Session(engine) as session:
            event = AuditEvent(
                tenant_id=tenant_id,
                thread_id=thread_id,
                actor_type=actor_type,
                actor_id=actor_id,
                event_type=event_type,
                event_payload=redact_sensitive_data(event_payload),
            )
            session.add(event)
            session.commit()
    except Exception as exc:
        logger.exception(
            "Failed to log audit event (event_type=%s, thread_id=%s)", event_type, thread_id
        )
        raise AuditPersistenceError("Mandatory audit persistence failed") from exc
