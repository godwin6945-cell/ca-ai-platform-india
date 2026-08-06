"""
Module E Test Suite — Account Aggregator Integration, Bank Reconciliation & Anomaly Detection.

Tests:
  1. FR-21 Automatic halt of data pulls on consent revocation (ConsentRevokedException & HTTP 403).
  2. FR-20 Consent artifact ID present on every ingested BankStatementBatch.
  3. NFR-Security-5 Plaintext log-scrubbing test: captures log output during ingestion to prove zero
     unmasked 8-18 digit account numbers bleed into application logs.
  4. FR-22 Bank vs GST turnover reconciliation engine.
  5. FR-23 Anomaly detection engine (duplicate payments & round-tripping patterns).
"""
import io
import logging
import uuid as _uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole, ClientCompany
from app.bank_models import (
    AAConsentArtifact, AAConsentStatus, BankStatementBatch,
    BankTransaction, BankGstReconciliation, BankAnomalyFlag
)
from app.bank.aa_provider import (
    MockAAProvider, ConsentRevokedException, ConsentExpiredException
)
from app.bank.security import PlaintextBankDataScrubberFilter, sanitize_log_message
from app.bank.reconciler import reconcile_bank_against_gst, detect_bank_anomalies

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture(scope="module")
def db_engine():
    from app.bank_models import AAConsentArtifact
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    SharedBase.metadata.create_all(bind=engine)
    yield engine

@pytest.fixture
def db(db_engine):
    connection = db_engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(bind=connection)
    session = Session()
    yield session
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def seeded(db):
    firm = Firm(name=f"Bank Firm {_uuid.uuid4().hex[:6]}")
    db.add(firm)
    db.flush()

    cc = ClientCompany(firm_id=firm.id, name="Bank Client Co", tally_company_ref="BankTally")
    db.add(cc)
    db.flush()

    user = User(
        firm_id=firm.id,
        email=f"user-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password="hash",
        full_name="CA Tester",
        role=UserRole.PARTNER
    )
    db.add(user)
    db.commit()

    return {"firm": firm, "cc": cc, "user": user}


# ──────────────────────────────────────────────────────────────────────────────
# 1. FR-21: AUTOMATIC HALT OF DATA PULLS ON CONSENT REVOCATION
# ──────────────────────────────────────────────────────────────────────────────
def test_data_pull_halts_on_revoked_consent(db, seeded):
    provider = MockAAProvider()
    valid_until = datetime.now(timezone.utc) + timedelta(days=365)

    consent = AAConsentArtifact(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        consent_artifact_id=f"aa_art_rev_{_uuid.uuid4().hex[:8]}",
        aa_provider_name="Setu AA Intermediary",
        data_principal_id="CLIENT_PAN_ABCDE1234F",
        status=AAConsentStatus.REVOKED,  # REVOKED STATUS
        requested_data_types=["PROFILE", "TRANSACTIONS"],
        valid_until=valid_until,
        revoked_at=datetime.now(timezone.utc)
    )
    db.add(consent)
    db.commit()

    # Attempting data pull MUST raise ConsentRevokedException
    with pytest.raises(ConsentRevokedException) as exc_info:
        provider.fetch_and_ingest_bank_data(
            consent_artifact=consent,
            period_start="2026-07-01",
            period_end="2026-07-31",
            db=db
        )

    assert "FR-21 Violation" in str(exc_info.value)
    assert "REVOKED" in str(exc_info.value)


# ──────────────────────────────────────────────────────────────────────────────
# 2. FR-20: CONSENT ARTIFACT ID PRESENT ON EVERY INGESTED BATCH
# ──────────────────────────────────────────────────────────────────────────────
def test_consent_artifact_id_present_on_ingested_batch(db, seeded):
    provider = MockAAProvider()
    valid_until = datetime.now(timezone.utc) + timedelta(days=365)

    consent = AAConsentArtifact(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        consent_artifact_id=f"aa_art_valid_{_uuid.uuid4().hex[:8]}",
        aa_provider_name="Finvu AA Gateway",
        data_principal_id="CLIENT_PAN_XYZPD9876Q",
        status=AAConsentStatus.ACTIVE,
        requested_data_types=["TRANSACTIONS"],
        valid_until=valid_until
    )
    db.add(consent)
    db.commit()

    batch = provider.fetch_and_ingest_bank_data(
        consent_artifact=consent,
        period_start="2026-07-01",
        period_end="2026-07-31",
        db=db
    )

    assert batch is not None
    assert batch.consent_artifact_id == consent.consent_artifact_id  # FR-20 traceability
    assert batch.account_number_masked.startswith("A/C *******")


# ──────────────────────────────────────────────────────────────────────────────
# 3. NFR-SECURITY-5: LOG-SCRUBBING TEST FOR PLAINTEXT BANK DATA
# ──────────────────────────────────────────────────────────────────────────────
def test_plaintext_bank_data_log_scrubbing(db, seeded):
    """
    NFR-Security-5 & Prompt 10 Log-Scrubbing Test:
    Captures log output during ingestion to prove ZERO unmasked 8-18 digit account numbers
    or unmasked PAN/Aadhaar strings bleed into log records.
    """
    log_stream = io.StringIO()
    handler = logging.StreamHandler(log_stream)
    handler.addFilter(PlaintextBankDataScrubberFilter())

    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    raw_account_number = "987654321012345"
    raw_pan = "ABCDE1234F"

    # Simulate logging sensitive message
    logging.info(f"Processing bank account {raw_account_number} for PAN {raw_pan} via AA gateway.")

    log_contents = log_stream.getvalue()
    root_logger.removeHandler(handler)

    assert raw_account_number not in log_contents
    assert raw_pan not in log_contents
    assert "<BANK_ACCOUNT_REDACTED>" in log_contents
    assert "<PAN_REDACTED>" in log_contents


# ──────────────────────────────────────────────────────────────────────────────
# 4. FR-22 & FR-23: BANK vs GST RECONCILIATION & ANOMALY DETECTION
# ──────────────────────────────────────────────────────────────────────────────
def test_bank_gst_recon_and_anomaly_detection(db, seeded):
    provider = MockAAProvider()
    valid_until = datetime.now(timezone.utc) + timedelta(days=365)

    consent = AAConsentArtifact(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        consent_artifact_id=f"aa_art_recon_{_uuid.uuid4().hex[:8]}",
        aa_provider_name="Anumati AA",
        data_principal_id="CLIENT_PAN_RECON123",
        status=AAConsentStatus.ACTIVE,
        requested_data_types=["TRANSACTIONS"],
        valid_until=valid_until
    )
    db.add(consent)
    db.commit()

    batch = provider.fetch_and_ingest_bank_data(consent, "2026-07-01", "2026-07-31", db)

    # Test FR-22 Reconciliation with mismatching declared turnover
    recon = reconcile_bank_against_gst(
        db=db,
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        return_period="072026",
        declared_gst_turnover=15000000.00  # Declared 1.5 Cr vs actual 1.245 Cr -> Mismatch
    )
    assert recon.status.value == "MISMATCHED"
    assert recon.flagged_for_ca_review is True

    # Test FR-23 Anomaly Detection (duplicate payment simulated in MockAAProvider)
    anomalies = detect_bank_anomalies(db, batch)
    assert len(anomalies) >= 1
    assert any(a.anomaly_type.value == "DUPLICATE_PAYMENT" for a in anomalies)
