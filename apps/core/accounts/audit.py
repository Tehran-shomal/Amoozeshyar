"""Best-effort persistence for security-sensitive account events."""

import ipaddress
import logging

from django.db import DatabaseError

from apps.core.models import SecurityAuditEvent

logger = logging.getLogger(__name__)


def record_security_event(
    event_type,
    *,
    request=None,
    actor=None,
    account=None,
    success=False,
    metadata=None,
):
    """Store minimal security telemetry without credentials or raw form data.

    REMOTE_ADDR is used rather than trusting client-supplied forwarding headers.
    Audit persistence is best-effort so a logging outage cannot silently change
    the authentication decision itself; the failure is sent to app logging.
    """
    remote_addr = request.META.get("REMOTE_ADDR") if request is not None else None
    if remote_addr:
        try:
            remote_addr = str(ipaddress.ip_address(remote_addr))
        except ValueError:
            remote_addr = None
    user_agent = request.META.get("HTTP_USER_AGENT", "")[:512] if request else ""

    try:
        return SecurityAuditEvent.objects.create(
            event_type=event_type,
            actor=actor,
            account=account,
            success=success,
            ip_address=remote_addr,
            user_agent=user_agent,
            metadata=metadata or {},
        )
    except DatabaseError:
        logger.exception("Could not persist security audit event: %s", event_type)
        return None
