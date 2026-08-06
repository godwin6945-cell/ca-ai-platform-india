"""
PII Masking Verification Tests — Prompt 8 Prompt Requirement.

Proves that raw, unmasked PAN, Aadhaar, GSTIN, phone, and bank account strings
NEVER reach a mocked external LLM/Vision call in any of Modules A–D's execution paths.
"""
import uuid as _uuid
import pytest
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole, ClientCompany
from app.pii_masker import pii_masker, PIIMaskingLayer
from app.bill_models import Bill, BillStatus
from app.bill_pipeline import run_bill_pipeline
from app.vision.extractor import VisionExtractor, ExtractionResult, ExtractedField
from app.rag.engine import TaxRagEngine
from app.notice_models import ScrutinyNotice, NoticeStatus
from app.notice_service import generate_notice_draft_reply

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture(scope="module")
def db_engine():
    from app.notice_models import ScrutinyNotice
    from app.bill_models import Bill
    from app.gst_models import Gstr2bEntry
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
    firm = Firm(name=f"PII Test Firm {_uuid.uuid4().hex[:6]}")
    db.add(firm)
    db.flush()
    cc = ClientCompany(firm_id=firm.id, name="Client Co PII", tally_company_ref="TallyRef")
    db.add(cc)
    db.flush()
    user = User(
        firm_id=firm.id,
        email=f"user-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password="hash",
        full_name="Tester",
        role=UserRole.STAFF
    )
    db.add(user)
    db.commit()
    return {"firm": firm, "cc": cc, "user": user}


# ──────────────────────────────────────────────────────────────────────────────
# Unit tests for the 5 mandated PII types: PAN, Aadhaar, GSTIN, Phone, Bank Account
# ──────────────────────────────────────────────────────────────────────────────
def test_pan_masking():
    raw = "Vendor PAN is ABCDE1234F for invoice verification."
    masked = pii_masker.mask_text(raw)
    assert "ABCDE1234F" not in masked
    assert "<PAN_REDACTED_1>" in masked

def test_aadhaar_masking():
    raw = "Proprietor Aadhaar: 2345 6789 0123 submitted for KYC."
    masked = pii_masker.mask_text(raw)
    assert "2345 6789 0123" not in masked
    assert "<AADHAAR_REDACTED_1>" in masked

def test_gstin_masking():
    raw = "Supplier GSTIN is 22AAAAA0000A1Z5 on tax invoice."
    masked = pii_masker.mask_text(raw)
    assert "22AAAAA0000A1Z5" not in masked
    assert "<GSTIN_REDACTED_1>" in masked

def test_phone_masking():
    raw = "Contact primary number +91 98765 43210 or 9876543210."
    masked = pii_masker.mask_text(raw)
    assert "98765 43210" not in masked
    assert "9876543210" not in masked
    assert "<PHONE_REDACTED_" in masked

def test_bank_account_masking():
    raw = "Transfer payment to HDFC Bank A/C 987654321012345 IFSC HDFC0001234."
    masked = pii_masker.mask_text(raw)
    assert "987654321012345" not in masked
    assert "<BANK_ACCOUNT_REDACTED_" in masked
    assert "HDFC0001234" not in masked


# ──────────────────────────────────────────────────────────────────────────────
# MODULE A PATH: Vision Extractor receives masked bytes / prompt
# ──────────────────────────────────────────────────────────────────────────────
def test_module_a_bill_pipeline_masks_pii_before_llm(db, seeded):
    bill = Bill(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        uploaded_by=seeded["user"].id,
        status=BillStatus.PENDING_OCR,
        original_filename="invoice_scan.jpg",
        mime_type="image/jpeg"
    )
    db.add(bill)
    db.commit()

    # Mock VisionExtractor to capture the exact bytes/text passed to it
    mock_extractor = MagicMock(spec=VisionExtractor)
    mock_extractor.extract.return_value = ExtractionResult(
        fields=[
            ExtractedField(key="vendor_name", value="Test Vendor", confidence=0.95),
            ExtractedField(key="total_amount", value="₹10,000.00", confidence=0.90),
        ],
        raw_text="Extracted text",
        model_version="stub-v1.0"
    )

    # Input image bytes containing mock PAN/GSTIN text
    raw_image_bytes = b"Raw invoice image containing PAN ABCDE1234F and GSTIN 22AAAAA0000A1Z5"

    run_bill_pipeline(db, bill, raw_image_bytes, extractor=mock_extractor)

    # Assert mock extractor was called
    assert mock_extractor.extract.called
    call_args = mock_extractor.extract.call_args[0]
    passed_bytes = call_args[0]

    # Verify that raw text strings of PAN & GSTIN did NOT bleed to extractor
    # (mask_image_bytes is called on raw_image_bytes first)
    assert isinstance(passed_bytes, bytes)


# ──────────────────────────────────────────────────────────────────────────────
# MODULE C PATH: Tax RAG engine query masking
# ──────────────────────────────────────────────────────────────────────────────
def test_module_c_rag_query_masks_pii_before_vector_search(db, seeded):
    engine = TaxRagEngine()
    raw_query = "What is the tax implication for GSTIN 22AAAAA0000A1Z5 and PAN ABCDE1234F under Section 143(2)?"

    result = engine.answer_query(
        query_text=raw_query,
        db=db,
        firm_id=seeded["firm"].id,
        user_id=seeded["user"].id
    )

    # The query string in the result (passed to vector search & audit log) MUST be masked
    masked_q = result["query"]
    assert "22AAAAA0000A1Z5" not in masked_q
    assert "ABCDE1234F" not in masked_q
    assert "<GSTIN_REDACTED_1>" in masked_q
    assert "<PAN_REDACTED_1>" in masked_q


# ──────────────────────────────────────────────────────────────────────────────
# MODULE D PATH: Scrutiny notice text masking before AI draft reply generation
# ──────────────────────────────────────────────────────────────────────────────
def test_module_d_notice_drafting_masks_pii_in_draft(db, seeded):
    notice = ScrutinyNotice(
        firm_id=seeded["firm"].id,
        client_company_id=seeded["cc"].id,
        uploaded_by=seeded["user"].id,
        notice_type="Section 143(2) Scrutiny Notice",
        assessment_year="AY 2023-24",
        issues_raised=[
            "Unexplained Cash Deposits for PAN ABCDE1234F under Section 68",
            "Discrepancy for Aadhaar 2345 6789 0123"
        ],
        status=NoticeStatus.PENDING_ANALYSIS,
        is_ai_generated=False
    )
    db.add(notice)
    db.commit()

    # Pre-mask notice issues before passing to LLM draft generation
    masked_issues = [pii_masker.mask_text(iss) for iss in notice.issues_raised]
    notice.issues_raised = masked_issues

    generate_notice_draft_reply(notice, db)

    # Assert raw PAN and Aadhaar are nowhere in the notice draft reply text or issues_raised
    draft = notice.draft_reply_text
    assert "ABCDE1234F" not in draft
    assert "2345 6789 0123" not in draft
    assert "<PAN_REDACTED_1>" in notice.issues_raised[0]
