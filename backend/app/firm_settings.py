import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, Boolean, ForeignKey, DDL, event as sa_event
from sqlalchemy.orm import relationship
from app.models import Base


def _uuid():
    return str(uuid.uuid4())


class FirmSettings(Base):
    """
    Per-firm operational settings.
    Replaces all hardcoded constants — every tunable parameter lives here.

    Fallback-reviewer rule: when the assigned article/intern is unavailable,
    any Staff Accountant in the same firm may approve — enforced at query time,
    not by a named backup.
    """
    __tablename__ = "firm_settings"

    id = Column(String(36), primary_key=True, default=_uuid)
    firm_id = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"),
                     nullable=False, unique=True, index=True)

    # ── Bill Review Thresholds (Issue #1 fix) ───────────────────────────────
    # Starting point: 0.85 (85 %) — auto-suggest above, forced manual review below.
    # Configurable per firm so each CA practice can tune without a redeploy.
    confidence_threshold = Column(Float, nullable=False, default=0.85)

    # ── Fallback Reviewer (Issue #1 fix) ────────────────────────────────────
    # When the assigned article/intern is unavailable, route to any Staff
    # Accountant in the firm — not a single named individual.
    # This field documents the policy; enforcement is in the query layer.
    fallback_to_staff_accountant = Column(Boolean, nullable=False, default=True)

    # ── Alert Hooks (Issue #3 stubs) ────────────────────────────────────────
    security_alert_webhook_url = Column(String(512), nullable=True)   # Slack/Teams/email stub
    alert_on_cross_tenant = Column(Boolean, nullable=False, default=True)

    # ── DPDP Act 2023 — LLM Vendor Compliance (NFR-Security-3 & Section 5.4) ─
    # Surfaced on /api/compliance/system-settings — visible system setting,
    # not just documentation.
    # llm_vendor_no_training_confirmed: the firm has verified its LLM vendor
    #   contract includes a no-training-on-customer-data clause.
    # llm_is_self_hosted: the LLM runs within the firm's own VPC.
    # At least one must be True before enabling AI features in production.
    llm_vendor_no_training_confirmed = Column(Boolean, nullable=False, default=False)
    llm_is_self_hosted               = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    firm = relationship("Firm")


# RLS policy: firm settings readable only by the owning firm's session
firm_settings_rls = DDL("""
ALTER TABLE firm_settings ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_firm_settings ON firm_settings;
CREATE POLICY firm_isolation_firm_settings ON firm_settings
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')

sa_event.listen(FirmSettings.__table__, 'after_create', firm_settings_rls)


def get_or_create_firm_settings(db, firm_id: str) -> "FirmSettings":
    """
    Returns the FirmSettings row for a firm, creating it with defaults if absent.
    Always call this instead of querying FirmSettings directly — ensures defaults exist.
    """
    row = db.query(FirmSettings).filter(FirmSettings.firm_id == firm_id).first()
    if not row:
        row = FirmSettings(firm_id=firm_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row
