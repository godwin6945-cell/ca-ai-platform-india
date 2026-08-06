import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, DateTime, Enum, JSON, Text, ForeignKey, Boolean, DDL, event as sa_event
)
from sqlalchemy.orm import relationship
from app.models import Base

def _uuid():
    return str(uuid.uuid4())

class NoticeStatus(str, enum.Enum):
    PENDING_ANALYSIS       = "pending_analysis"
    ANALYZED_DRAFT_READY   = "analyzed_draft_ready"
    DRAFT_PENDING_SIGNOFF  = "draft_pending_signoff"
    APPROVED_READY_TO_SEND = "approved_ready_to_send"
    REJECTED               = "rejected"

class ScrutinyNotice(Base):
    """
    Stores uploaded Income Tax / GST scrutiny notices and AI-generated draft replies.
    Multi-tenant isolation via firm_id and client_company_id.
    """
    __tablename__ = "scrutiny_notices"

    id                   = Column(String(36), primary_key=True, default=_uuid)
    firm_id              = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id    = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by          = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    notice_type          = Column(String(100), nullable=True)   # e.g., Section 142(1), Section 143(2), Section 148
    assessment_year      = Column(String(20), nullable=True)    # e.g., AY 2023-24
    issues_raised        = Column(JSON, nullable=True)          # List of extracted issues
    original_filename    = Column(String(255), nullable=True)
    storage_ref          = Column(String(512), nullable=True)

    # FR-17: Data model explicit AI label flag
    is_ai_generated      = Column(Boolean, default=True, nullable=False)
    draft_reply_text     = Column(Text, nullable=True)
    itat_precedents      = Column(JSON, nullable=True)          # List of cited ITAT/High Court precedents
    ledger_cross_ref     = Column(JSON, nullable=True)          # Cross-referenced ledger data

    status               = Column(Enum(NoticeStatus), default=NoticeStatus.PENDING_ANALYSIS, nullable=False, index=True)
    
    # FR-18: Audit trail sign-off fields
    approved_by          = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at          = Column(DateTime(timezone=True), nullable=True)
    rejection_reason     = Column(Text, nullable=True)

    created_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    firm                 = relationship("Firm")
    client_company       = relationship("ClientCompany")

# RLS Policy for Scrutiny Notices
notice_rls = DDL("""
ALTER TABLE scrutiny_notices ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_notices ON scrutiny_notices;
CREATE POLICY firm_isolation_notices ON scrutiny_notices
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')

sa_event.listen(ScrutinyNotice.__table__, 'after_create', notice_rls)
