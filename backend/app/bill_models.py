import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, Enum, JSON, Text, ForeignKey, Boolean, DDL, event
from sqlalchemy.orm import relationship
from app.models import Base


def _uuid():
    return str(uuid.uuid4())


class BillStatus(str, enum.Enum):
    PENDING_OCR    = "pending_ocr"
    OCR_COMPLETE   = "ocr_complete"
    OCR_FAILED     = "ocr_failed"
    DRAFT_READY    = "draft_ready"
    APPROVED       = "approved"
    REJECTED       = "rejected"
    POSTING        = "posting"
    POSTED         = "posted"
    POST_FAILED    = "post_failed"


class VoucherType(str, enum.Enum):
    PURCHASE = "Purchase"
    PAYMENT  = "Payment"
    JOURNAL  = "Journal"


class Bill(Base):
    """
    Stores uploaded bill images + OCR extraction state.
    firm_id + client_company_id provide multi-tenant scoping.
    """
    __tablename__ = "bills"

    id                   = Column(String(36), primary_key=True, default=_uuid)
    firm_id              = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id    = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)

    uploaded_by          = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source               = Column(String(50), default="direct_upload")  # direct_upload | whatsapp
    original_filename    = Column(String(255), nullable=True)
    mime_type            = Column(String(100), nullable=True)
    # Stores blob path/key — actual bytes go to object storage, not DB
    storage_ref          = Column(String(512), nullable=True)

    status               = Column(Enum(BillStatus), default=BillStatus.PENDING_OCR, nullable=False, index=True)
    ocr_result           = Column(JSON, nullable=True)   # Full ExtractionResult.to_dict()
    confidence_threshold = Column(Float, nullable=True)  # Firm-level threshold at time of extraction
    low_confidence_fields = Column(JSON, nullable=True)  # List of field keys below threshold
    human_corrections    = Column(JSON, nullable=True)   # Dict of key -> corrected value

    draft_voucher        = Column(JSON, nullable=True)   # Serialised DraftVoucher
    voucher_type         = Column(Enum(VoucherType), nullable=True)
    idempotency_key      = Column(String(36), unique=True, nullable=True)  # Used for Tally posting

    approved_by          = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at          = Column(DateTime(timezone=True), nullable=True)
    rejection_reason     = Column(Text, nullable=True)

    tally_post_result    = Column(JSON, nullable=True)

    created_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
                                  onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    firm            = relationship("Firm")
    client_company  = relationship("ClientCompany")


# Attach RLS policy for bills table (Postgres-only)
from sqlalchemy import DDL, event as sa_event

bill_rls = DDL("""
ALTER TABLE bills ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_bills ON bills;
CREATE POLICY firm_isolation_bills ON bills
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')

sa_event.listen(Bill.__table__, 'after_create', bill_rls)
