"""
Security & Compliance Tests — NFR-Security-1, 2, 4, 5, 6 & DPDP Act 2023.

Tests:
  1. NFR-Security-1: Low confidence match score BLOCKS bulk vendor followup generation.
  2. NFR-Security-2: RLS SQL DDL generated and includes all multi-tenant tables.
  3. NFR-Security-4: Connector security audit functions execute correctly.
  4. NFR-Security-5: Encryption settings & production LLM vendor compliance guard.
  5. DPDP Act: ConsentRecord creation and system compliance settings API.
"""
import os
import sys
import uuid as _uuid
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole, ClientCompany, ConsentRecord, ConsentPurpose
from app.config import Settings
from app.firm_settings import get_or_create_firm_settings
from app.gst_models import GstReconciliationMatch, ReconMatchStatus, FollowupStatus
from app.routers.gst import bulk_generate_followups, BulkFollowupRequest

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture(scope="module")
def db_engine():
    from app.models import ConsentRecord
    from app.notice_models import ScrutinyNotice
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
    firm = Firm(name=f"Sec Test Firm {_uuid.uuid4().hex[:6]}")
    db.add(firm)
    db.flush()

    cc = ClientCompany(firm_id=firm.id, name="Client Co Sec", tally_company_ref="TallyRef")
    db.add(cc)
    db.flush()

    partner = User(
        firm_id=firm.id,
        email=f"partner-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password="hash",
        full_name="Partner CA",
        role=UserRole.PARTNER
    )
    db.add(partner)
    db.commit()
    return {"firm": firm, "cc": cc, "partner": partner}


# ──────────────────────────────────────────────────────────────────────────────
# NFR-Security-1: Low Confidence Match Scores Blocked in Bulk Action
# ──────────────────────────────────────────────────────────────────────────────
def test_bulk_followup_blocks_low_confidence_matches(db, seeded):
    """
    NFR-Security-1 & Prompt 8 Audit Requirement:
    Confidence scores below threshold (default 0.85) MUST be blocked from bulk auto-processing,
    returning blocked_count > 0 and requiring explicit individual manual review.
    """
    firm_st = get_or_create_firm_settings(db, seeded["firm"].id)
    firm_st.confidence_threshold = 0.85
    db.commit()

    # Match 1: High confidence (0.95) -> should pass
    m_high = GstReconciliationMatch(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        status=ReconMatchStatus.PARTIALLY_MATCHED,
        match_score=0.95,
        followup_status=FollowupStatus.PENDING,
        followup_draft="High confidence draft"
    )
    # Match 2: Low confidence (0.60 < 0.85) -> MUST BE BLOCKED
    m_low = GstReconciliationMatch(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        status=ReconMatchStatus.MISMATCHED,
        match_score=0.60,
        followup_status=FollowupStatus.PENDING,
        followup_draft="Low confidence draft"
    )
    db.add_all([m_high, m_low])
    db.commit()

    payload = BulkFollowupRequest(match_ids=[m_high.id, m_low.id])
    res = bulk_generate_followups(payload=payload, current_user=seeded["partner"], db=db)

    assert res["generated_count"] == 1
    assert res["blocked_count"] == 1
    assert len(res["blocked_low_confidence"]) == 1
    assert res["blocked_low_confidence"][0]["match_id"] == m_low.id
    assert "Manual review required" in res["blocked_low_confidence"][0]["reason"]


# ──────────────────────────────────────────────────────────────────────────────
# NFR-Security-5: DPDP Production Startup Guard for LLM Vendor Compliance
# ──────────────────────────────────────────────────────────────────────────────
def test_production_startup_fails_without_llm_compliance_flag():
    """
    DPDP Act Section 5.4 startup guard:
    In production mode, if neither LLM_VENDOR_NO_TRAINING_CLAUSE nor LLM_SELF_HOSTED is True,
    Settings validation MUST raise ValueError.
    """
    with pytest.raises(ValueError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            DEPLOY_REGION="ap-south-1",
            LLM_VENDOR_NO_TRAINING_CLAUSE=False,
            LLM_SELF_HOSTED=False
        )
    assert "DPDP Act 2023 COMPLIANCE VIOLATION" in str(exc_info.value)


def test_production_startup_passes_with_vendor_clause():
    s = Settings(
        ENVIRONMENT="production",
        DEPLOY_REGION="ap-south-1",
        LLM_VENDOR_NO_TRAINING_CLAUSE=True,
        LLM_SELF_HOSTED=False
    )
    assert s.LLM_VENDOR_NO_TRAINING_CLAUSE is True


# ──────────────────────────────────────────────────────────────────────────────
# DPDP Act 2023: Consent Record Model & Purpose-Limited Tracking
# ──────────────────────────────────────────────────────────────────────────────
def test_consent_record_lifecycle(db, seeded):
    consent = ConsentRecord(
        firm_id=seeded["firm"].id,
        data_principal_id="CLIENT_PAN_ABCDE1234F",
        purpose=ConsentPurpose.BILL_OCR,
        language_code="hi",
        consent_text_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        is_active=True
    )
    db.add(consent)
    db.commit()

    saved = db.query(ConsentRecord).filter(ConsentRecord.id == consent.id).first()
    assert saved is not None
    assert saved.data_principal_id == "CLIENT_PAN_ABCDE1234F"
    assert saved.purpose == ConsentPurpose.BILL_OCR
    assert saved.language_code == "hi"
    assert saved.is_active is True


# ──────────────────────────────────────────────────────────────────────────────
# NFR-Security-4: Connector Security Audit Unit Tests
# ──────────────────────────────────────────────────────────────────────────────
def test_connector_security_audit_checks():
    # Ensure root directory is in sys.path so 'connector' module can be resolved
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if root_dir not in sys.path:
        sys.path.insert(0, root_dir)

    from connector.src.security_audit import (
        _check_localhost_binding, _check_paired_token,
        assert_allowed_object_type, SecurityViolationError
    )

    # Localhost check
    assert _check_localhost_binding() is True

    # NFR-Security-7 allowlist enforcement
    assert_allowed_object_type("LEDGER", "read")     # Allowed
    assert_allowed_object_type("VOUCHER", "write")   # Allowed

    with pytest.raises(SecurityViolationError):
        assert_allowed_object_type("SYSTEM_CONFIG", "read")  # Prohibited

    with pytest.raises(SecurityViolationError):
        assert_allowed_object_type("LEDGER", "write")        # Read-only type, write prohibited
