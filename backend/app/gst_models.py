import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Float, DateTime, Enum, JSON, Text, ForeignKey, DDL, event as sa_event
)
from sqlalchemy.orm import relationship
from app.models import Base

def _uuid():
    return str(uuid.uuid4())

class ReconMatchStatus(str, enum.Enum):
    MATCHED           = "MATCHED"
    PARTIALLY_MATCHED = "PARTIALLY_MATCHED"
    MISMATCHED        = "MISMATCHED"

class FollowupStatus(str, enum.Enum):
    NOT_NEEDED = "NOT_NEEDED"
    PENDING    = "PENDING"
    DRAFTED    = "DRAFTED"
    SENT       = "SENT"

class Gstr2bEntry(Base):
    """GSTR-2B line items pulled from GSTN API."""
    __tablename__ = "gstr2b_entries"

    id                = Column(String(36), primary_key=True, default=_uuid)
    firm_id           = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    
    gstin             = Column(String(15), nullable=False, index=True)
    supplier_name     = Column(String(255), nullable=False)
    invoice_number    = Column(String(100), nullable=False, index=True)
    invoice_date      = Column(String(10), nullable=False)  # YYYY-MM-DD
    taxable_value     = Column(Float, nullable=False)
    cgst              = Column(Float, default=0.0)
    sgst              = Column(Float, default=0.0)
    igst              = Column(Float, default=0.0)
    total_amount      = Column(Float, nullable=False)
    filing_period     = Column(String(10), nullable=False)  # MMYYYY

    created_at        = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

# RLS policy for gstr2b_entries
gstr2b_rls = DDL("""
ALTER TABLE gstr2b_entries ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_gstr2b ON gstr2b_entries;
CREATE POLICY firm_isolation_gstr2b ON gstr2b_entries
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')
sa_event.listen(Gstr2bEntry.__table__, 'after_create', gstr2b_rls)


class PurchaseRegisterEntry(Base):
    """Purchase ledger vouchers synced from Tally Prime."""
    __tablename__ = "purchase_register_entries"

    id                = Column(String(36), primary_key=True, default=_uuid)
    firm_id           = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    
    tally_guid        = Column(String(100), nullable=True)
    supplier_gstin    = Column(String(15), nullable=True, index=True)
    supplier_name     = Column(String(255), nullable=False)
    voucher_number    = Column(String(100), nullable=False, index=True)
    voucher_date      = Column(String(10), nullable=False)  # YYYY-MM-DD
    taxable_value     = Column(Float, default=0.0)
    cgst              = Column(Float, default=0.0)
    sgst              = Column(Float, default=0.0)
    igst              = Column(Float, default=0.0)
    total_amount      = Column(Float, nullable=False)

    created_at        = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

# RLS policy for purchase_register_entries
purchase_reg_rls = DDL("""
ALTER TABLE purchase_register_entries ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_purchase_reg ON purchase_register_entries;
CREATE POLICY firm_isolation_purchase_reg ON purchase_register_entries
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')
sa_event.listen(PurchaseRegisterEntry.__table__, 'after_create', purchase_reg_rls)


class GstReconciliationMatch(Base):
    """Results of matching GSTR-2B vs Tally Purchase Register."""
    __tablename__ = "gst_reconciliation_matches"

    id                = Column(String(36), primary_key=True, default=_uuid)
    firm_id           = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    
    gstr2b_entry_id   = Column(String(36), ForeignKey("gstr2b_entries.id", ondelete="SET NULL"), nullable=True)
    purchase_entry_id = Column(String(36), ForeignKey("purchase_register_entries.id", ondelete="SET NULL"), nullable=True)

    status            = Column(Enum(ReconMatchStatus), nullable=False, default=ReconMatchStatus.MISMATCHED, index=True)
    match_score       = Column(Float, default=0.0)
    discrepancy_details = Column(JSON, nullable=True)   # Dict of field -> mismatch explanation

    followup_status   = Column(Enum(FollowupStatus), default=FollowupStatus.NOT_NEEDED)
    followup_draft    = Column(JSON, nullable=True)     # Dict with email_body, whatsapp_text, recipient

    updated_at        = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

# RLS policy for gst_reconciliation_matches
recon_match_rls = DDL("""
ALTER TABLE gst_reconciliation_matches ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS firm_isolation_recon_matches ON gst_reconciliation_matches;
CREATE POLICY firm_isolation_recon_matches ON gst_reconciliation_matches
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')
sa_event.listen(GstReconciliationMatch.__table__, 'after_create', recon_match_rls)
