import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Float, DateTime, Enum, JSON, Text, ForeignKey, Boolean, Integer, DDL, event as sa_event
)
from sqlalchemy.orm import relationship
from app.models import Base

def _uuid():
    return str(uuid.uuid4())

class AAConsentStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACTIVE  = "ACTIVE"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"

class BankReconStatus(str, enum.Enum):
    MATCHED    = "MATCHED"
    MISMATCHED = "MISMATCHED"

class AnomalyType(str, enum.Enum):
    DUPLICATE_PAYMENT  = "DUPLICATE_PAYMENT"
    ROUND_TRIPPING     = "ROUND_TRIPPING"
    UNUSUAL_VOLATILITY = "UNUSUAL_VOLATILITY"

class AnomalySeverity(str, enum.Enum):
    HIGH   = "HIGH"
    MEDIUM = "MEDIUM"
    LOW    = "LOW"


class AAConsentArtifact(Base):
    """
    FR-19 & FR-20: Account Aggregator Consent Artifact.
    Stores licensed AA intermediary consent details and artifact ID.
    NO banking credentials stored, NO screen scraping.
    """
    __tablename__ = "aa_consent_artifacts"

    id                   = Column(String(36), primary_key=True, default=_uuid)
    firm_id              = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id    = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)

    consent_artifact_id  = Column(String(255), nullable=False, unique=True, index=True)  # FR-20 traceability
    aa_provider_name     = Column(String(100), nullable=False, default="Setu AA Intermediary")  # Setu, Finvu, Anumati
    data_principal_id    = Column(String(255), nullable=False, index=True)

    status               = Column(Enum(AAConsentStatus), nullable=False, default=AAConsentStatus.ACTIVE)
    requested_data_types = Column(JSON, nullable=False)  # ["PROFILE", "SUMMARY", "TRANSACTIONS"]
    valid_until          = Column(DateTime(timezone=True), nullable=False)

    created_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    revoked_at           = Column(DateTime(timezone=True), nullable=True)

    firm           = relationship("Firm")
    client_company = relationship("ClientCompany")


class BankStatementBatch(Base):
    """
    FR-20: Batch of bank statement data ingested via Account Aggregator.
    Always carries consent_artifact_id for auditability.
    Account number is stored masked (NFR-Security-5).
    """
    __tablename__ = "bank_statement_batches"

    id                    = Column(String(36), primary_key=True, default=_uuid)
    firm_id               = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id     = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)

    consent_artifact_id   = Column(String(255), ForeignKey("aa_consent_artifacts.consent_artifact_id", ondelete="CASCADE"), nullable=False, index=True)
    account_number_masked = Column(String(50), nullable=False)   # e.g. A/C *******1234
    ifsc_code             = Column(String(11), nullable=False)
    bank_name             = Column(String(150), nullable=False, default="HDFC Bank")

    period_start          = Column(String(10), nullable=False)   # YYYY-MM-DD
    period_end            = Column(String(10), nullable=False)   # YYYY-MM-DD
    total_credits         = Column(Float, nullable=False, default=0.0)
    total_debits          = Column(Float, nullable=False, default=0.0)
    transaction_count     = Column(Integer, nullable=False, default=0)

    ingested_at           = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    consent_artifact = relationship("AAConsentArtifact")


class BankTransaction(Base):
    """Line-item bank transaction extracted from encrypted AA payload inside boundary."""
    __tablename__ = "bank_transactions"

    id                = Column(String(36), primary_key=True, default=_uuid)
    batch_id          = Column(String(36), ForeignKey("bank_statement_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    firm_id           = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)

    txn_date          = Column(String(10), nullable=False)   # YYYY-MM-DD
    narration_masked  = Column(String(255), nullable=False)  # PII masked narration
    amount            = Column(Float, nullable=False)
    txn_type          = Column(String(10), nullable=False)   # CREDIT / DEBIT
    balance_after     = Column(Float, nullable=True)

    created_at        = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class BankGstReconciliation(Base):
    """
    FR-22: Automated Bank Cash Flow vs Declared GST Turnover Reconciliation.
    Cross-checks declared GSTR-3B turnover against actual bank cash flow credits.
    """
    __tablename__ = "bank_gst_reconciliations"

    id                    = Column(String(36), primary_key=True, default=_uuid)
    firm_id               = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id     = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)

    return_period         = Column(String(10), nullable=False)   # MMYYYY e.g. 072026
    declared_gst_turnover = Column(Float, nullable=False)
    actual_bank_cash_flow = Column(Float, nullable=False)
    turnover_discrepancy  = Column(Float, nullable=False)

    status                = Column(Enum(BankReconStatus), nullable=False, default=BankReconStatus.MATCHED)
    flagged_for_ca_review = Column(Boolean, nullable=False, default=False)
    notes                 = Column(Text, nullable=True)

    reconciled_at         = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class BankAnomalyFlag(Base):
    """
    FR-23: Bank Anomaly Detection Flags (duplicate payments, round-tripping).
    Flags anomalies ONLY for CA review — never takes autonomous action.
    """
    __tablename__ = "bank_anomaly_flags"

    id                = Column(String(36), primary_key=True, default=_uuid)
    firm_id           = Column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True)
    client_company_id = Column(String(36), ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id          = Column(String(36), ForeignKey("bank_statement_batches.id", ondelete="CASCADE"), nullable=False, index=True)

    anomaly_type      = Column(Enum(AnomalyType), nullable=False)
    severity          = Column(Enum(AnomalySeverity), nullable=False, default=AnomalySeverity.MEDIUM)
    description       = Column(Text, nullable=False)
    affected_txns_json = Column(JSON, nullable=True)

    flagged_at        = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    resolved          = Column(Boolean, nullable=False, default=False)


# ── RLS DDL for Module E tables ────────────────────────────────────────────────
bank_rls_sql = DDL("""
ALTER TABLE IF EXISTS aa_consent_artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS bank_statement_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS bank_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS bank_gst_reconciliations ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS bank_anomaly_flags ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS firm_isolation_aa_consent ON aa_consent_artifacts;
DROP POLICY IF EXISTS firm_isolation_bank_batches ON bank_statement_batches;
DROP POLICY IF EXISTS firm_isolation_bank_txns ON bank_transactions;
DROP POLICY IF EXISTS firm_isolation_bank_recon ON bank_gst_reconciliations;
DROP POLICY IF EXISTS firm_isolation_bank_anomalies ON bank_anomaly_flags;

CREATE POLICY firm_isolation_aa_consent ON aa_consent_artifacts USING (firm_id = current_setting('app.current_firm_id', true));
CREATE POLICY firm_isolation_bank_batches ON bank_statement_batches USING (firm_id = current_setting('app.current_firm_id', true));
CREATE POLICY firm_isolation_bank_txns ON bank_transactions USING (firm_id = current_setting('app.current_firm_id', true));
CREATE POLICY firm_isolation_bank_recon ON bank_gst_reconciliations USING (firm_id = current_setting('app.current_firm_id', true));
CREATE POLICY firm_isolation_bank_anomalies ON bank_anomaly_flags USING (firm_id = current_setting('app.current_firm_id', true));
""").execute_if(dialect='postgresql')

sa_event.listen(AAConsentArtifact.__table__, 'after_create', bank_rls_sql)
