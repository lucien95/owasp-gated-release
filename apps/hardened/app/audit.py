"""Audit trail. HARDENED (fixes F09, A09:2025 Security Logging and Alerting Failures).

Every money action writes an audit row (who, what, which claim, when) in the same
database transaction as the change, and one structured log line, so the access
log is no longer the only trace. Rows are only ever inserted by the app.

Limit, stated honestly: the app's database user can still UPDATE or DELETE these
rows. Real append-only needs a separate database role or an external log store.
"""

import logging

from sqlalchemy.orm import Session

from app.models import AuditEvent

log = logging.getLogger("claims.audit")


def record(db: Session, actor_id: int, action: str, claim_id: int | None = None, detail: str = "") -> None:
    db.add(AuditEvent(actor_id=actor_id, action=action, claim_id=claim_id, detail=detail))
    log.info("audit action=%s actor_id=%s claim_id=%s %s", action, actor_id, claim_id, detail)
