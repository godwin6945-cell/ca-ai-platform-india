import enum
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    Column, String, DateTime, Enum, ForeignKey, Integer, Float, Text, JSON, DDL, Boolean, event
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

def generate_uuid():
    return str(uuid.uuid4())

class UserRole(str, enum.Enum):
    PARTNER = "partner"           # Firm Owner / Partner / Principal CA
    ARTICLE = "article font"      # Article / Intern
    STAFF = "staff"               # Staff Accountant
    FIRM_ADMIN = "firm_admin"     # Firm Admin
    CLIENT = "client"             # End Client (Phase 2 placeholder)

class Firm(Base):
    __tablename__ = "firms"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    subscription_status = Column(String(50), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    client_companies = relationship("ClientCompany", back_populates="firm", cascade="all, delete-orphan")
    users = relationship("User", back_populates="firm", cascade="all, delete-orphan")


class ClientCompany(Base):
    __tablename__ = "client_companies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    firm_id = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    tally_company_ref = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    firm = relationship("Firm", back_populates="client_companies")


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    firm_id = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.STAFF)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    firm = relationship("Firm", back_populates="users")


class AuditLog(Base):
    """
    Immutable append-only audit trail table for AI decisions and human approvals.
    PostgreSQL triggers will prevent UPDATE and DELETE operations.
    """
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    firm_id = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="SET NULL"), nullable=True, index=True)
    
    input_ref = Column(String(255), nullable=False)
    output_ref = Column(String(255), nullable=False)
    confidence_score = Column(Float, nullable=True)
    model_version = Column(String(100), nullable=False)
    human_decision = Column(String(50), nullable=False)  # approved, rejected, modified
    decided_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class SecurityEvent(Base):
    """
    Records security anomalies, auth failures, and cross-tenant access attempts.
    """
    __tablename__ = "security_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    firm_id = Column(String(36), nullable=True, index=True)
    user_id = Column(String(36), nullable=True)
    event_type = Column(String(100), nullable=False)  # cross_tenant_access_attempt, auth_failure
    description = Column(Text, nullable=False)
    target_firm_id = Column(String(36), nullable=True)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class ConsentPurpose(str, enum.Enum):
    BILL_OCR     = "bill_ocr"        # Consent for OCR/Vision processing of bill images
    GST_RECON    = "gst_recon"       # Consent for GSTR-2B reconciliation
    TAX_RAG      = "tax_rag"         # Consent for RAG-based tax query answering
    NOTICE_DRAFT = "notice_draft"    # Consent for AI-generated notice reply drafting


class ConsentRecord(Base):
    """
    DPDP Act 2023 — Section 5.4 Consent Tracking.
    Purpose-limited, specific consent with per-principal records.
    Translation content (language_code) modeled now; actual translated text comes in Phase 2.
    """
    __tablename__ = "consent_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    firm_id = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)

    # The data principal whose consent is being recorded
    # (client name / PAN / unique identifier — not raw Aadhaar/phone per DPDP minimization)
    data_principal_id = Column(String(255), nullable=False, index=True)

    # Specific, purpose-limited consent (DPDP Act Section 6)
    purpose = Column(Enum(ConsentPurpose), nullable=False)

    # ISO-639-1 language code in which consent was presented (e.g. 'en', 'hi', 'mr')
    # Actual translated consent text is stored externally; we store a hash for tamper-evidence.
    language_code = Column(String(10), nullable=False, default="en")
    consent_text_hash = Column(String(64), nullable=True)  # SHA-256 of the presented consent text

    is_active = Column(Boolean, nullable=False, default=True)
    granted_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    withdrawn_at = Column(DateTime(timezone=True), nullable=True)  # Set on withdrawal; null if still active

    firm = relationship("Firm")


# --- DDL Triggers for Immutable AuditLog ---
prevent_audit_log_update_delete = DDL("""
CREATE OR REPLACE FUNCTION block_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'SECURITY VIOLATION: Audit log table is append-only. UPDATE and DELETE are prohibited.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_log_immutable_trg ON audit_log;
CREATE TRIGGER audit_log_immutable_trg
BEFORE UPDATE OR DELETE ON audit_log
FOR EACH ROW EXECUTE FUNCTION block_audit_log_mutation();
""").execute_if(dialect='postgresql')

event.listen(AuditLog.__table__, 'after_create', prevent_audit_log_update_delete)


# --- DDL for Row Level Security (RLS) Policies ---
# NFR-Security-2: ALL tables containing tenant data must have firm_id and be
# covered by an RLS policy. Enforced at the PostgreSQL layer, not just app filters.
enable_rls_sql = DDL("""
-- ── Core auth tables ──────────────────────────────────────────────────────────
ALTER TABLE client_companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;

-- ── Module A: Bills (Prompt 4) ────────────────────────────────────────────────
ALTER TABLE IF EXISTS bills ENABLE ROW LEVEL SECURITY;

-- ── Module B: GST Reconciliation (Prompt 5) ──────────────────────────────────
ALTER TABLE IF EXISTS gstr2b_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS purchase_register_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS gst_reconciliation_matches ENABLE ROW LEVEL SECURITY;

-- ── Module D: Scrutiny Notices (Prompt 7) ────────────────────────────────────
ALTER TABLE IF EXISTS scrutiny_notices ENABLE ROW LEVEL SECURITY;

-- ── Drop existing policies ───────────────────────────────────────────────────
DROP POLICY IF EXISTS firm_isolation_client_companies ON client_companies;
DROP POLICY IF EXISTS firm_isolation_users ON users;
DROP POLICY IF EXISTS firm_isolation_audit_log ON audit_log;
DROP POLICY IF EXISTS firm_isolation_consent_records ON consent_records;
DROP POLICY IF EXISTS firm_isolation_bills ON bills;
DROP POLICY IF EXISTS firm_isolation_gstr2b ON gstr2b_entries;
DROP POLICY IF EXISTS firm_isolation_purchase_register ON purchase_register_entries;
DROP POLICY IF EXISTS firm_isolation_gst_matches ON gst_reconciliation_matches;
DROP POLICY IF EXISTS firm_isolation_scrutiny_notices ON scrutiny_notices;

-- ── Create RLS Policies (session variable set by get_current_user dependency) ─
CREATE POLICY firm_isolation_client_companies ON client_companies
    USING (firm_id = current_setting('app.current_firm_id', true));

CREATE POLICY firm_isolation_users ON users
    USING (firm_id = current_setting('app.current_firm_id', true));

CREATE POLICY firm_isolation_audit_log ON audit_log
    USING (firm_id = current_setting('app.current_firm_id', true));

CREATE POLICY firm_isolation_consent_records ON consent_records
    USING (firm_id = current_setting('app.current_firm_id', true));

-- Module A
CREATE POLICY firm_isolation_bills ON bills
    USING (firm_id = current_setting('app.current_firm_id', true));

-- Module B
CREATE POLICY firm_isolation_gstr2b ON gstr2b_entries
    USING (firm_id = current_setting('app.current_firm_id', true));

CREATE POLICY firm_isolation_purchase_register ON purchase_register_entries
    USING (firm_id = current_setting('app.current_firm_id', true));

CREATE POLICY firm_isolation_gst_matches ON gst_reconciliation_matches
    USING (firm_id = current_setting('app.current_firm_id', true));

-- Module D
CREATE POLICY firm_isolation_scrutiny_notices ON scrutiny_notices
    USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')

event.listen(Base.metadata, 'after_create', enable_rls_sql)

