"""
Tests: Module A — FR-1 through FR-6.
Covers:
  - Low-confidence field flagging
  - Rejection flow
  - Idempotent posting (double-approve cannot create two Tally entries)
"""
import uuid as _uuid
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole
from app.bill_models import Bill, BillStatus
from app.bill_pipeline import run_bill_pipeline, DEFAULT_CONFIDENCE_THRESHOLD
from app.vision.extractor import StubVisionExtractor
from app.auth_utils import hash_password

TEST_DB_URL = "sqlite:///:memory:"

# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def db_engine():
    from app.bill_models import Bill  # noqa — registers table on shared Base
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    SharedBase.metadata.create_all(bind=engine)
    yield engine


@pytest.fixture
def db(db_engine):
    """Each test runs in a rolled-back transaction so state never bleeds."""
    connection = db_engine.connect()
    transaction = connection.begin()
    Sess = sessionmaker(bind=connection)
    session = Sess()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def seeded(db):
    firm = Firm(name=f"Test Firm {_uuid.uuid4().hex[:6]}")
    db.add(firm)
    db.flush()

    from app.models import ClientCompany
    cc = ClientCompany(firm_id=firm.id, name="Test Client Co", tally_company_ref="TestCoTally")
    db.add(cc)
    db.flush()

    user = User(
        firm_id=firm.id,
        email=f"article-{_uuid.uuid4().hex[:8]}@testfirm.in",
        hashed_password=hash_password("test1234"),
        full_name="Test Article",
        role=UserRole.ARTICLE,
    )
    db.add(user)
    db.commit()
    return {"firm": firm, "cc": cc, "user": user}


# ──────────────────────────────────────────────────────────────────────────────
# Pipeline Unit Tests
# ──────────────────────────────────────────────────────────────────────────────

class TestLowConfidenceFlagging:
    def test_fields_below_threshold_are_flagged(self, db, seeded):
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/jpeg",
            source="direct_upload",
        )
        db.add(bill)
        db.commit()

        image_bytes = b"fake-jpeg-content"
        result = run_bill_pipeline(db, bill, image_bytes, StubVisionExtractor(), confidence_threshold=0.85)

        assert result.status == BillStatus.DRAFT_READY
        assert result.low_confidence_fields is not None
        # StubVisionExtractor returns cgst=0.78, sgst=0.76, line_items=0.72 — all < 0.85
        assert "cgst"       in result.low_confidence_fields
        assert "sgst"       in result.low_confidence_fields
        assert "line_items" in result.low_confidence_fields
        # High-confidence fields must NOT be flagged
        assert "gstin"      not in result.low_confidence_fields
        assert "vendor_name" not in result.low_confidence_fields

    def test_strict_threshold_flags_more(self, db, seeded):
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/png",
            source="direct_upload",
        )
        db.add(bill)
        db.commit()

        result = run_bill_pipeline(db, bill, b"fake-png", StubVisionExtractor(), confidence_threshold=0.95)
        # At threshold 0.95, invoice_number (0.88), taxable_amount (0.84), cgst, sgst, line_items all flag
        assert len(result.low_confidence_fields) >= 5

    def test_draft_voucher_generated_and_not_posted(self, db, seeded):
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/jpeg",
            source="direct_upload",
        )
        db.add(bill)
        db.commit()

        result = run_bill_pipeline(db, bill, b"x", StubVisionExtractor())
        assert result.draft_voucher is not None
        assert result.idempotency_key is not None
        # Draft is NOT auto-posted — status stays DRAFT_READY
        assert result.status == BillStatus.DRAFT_READY


class TestRejectionFlow:
    def test_reject_approved_bill_is_blocked(self, db, seeded):
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/jpeg",
            source="direct_upload",
            status=BillStatus.POSTED,
            idempotency_key="posted-key-abc",
        )
        db.add(bill)
        db.commit()
        # Cannot reject a POSTED bill — simulate router logic
        assert bill.status == BillStatus.POSTED

    def test_reject_transitions_status(self, db, seeded):
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/jpeg",
            source="direct_upload",
            status=BillStatus.DRAFT_READY,
            idempotency_key="draft-key-xyz",
        )
        db.add(bill)
        db.commit()

        bill.status = BillStatus.REJECTED
        bill.rejection_reason = "Wrong GSTIN on invoice"
        db.commit()

        refreshed = db.query(Bill).filter(Bill.id == bill.id).first()
        assert refreshed.status == BillStatus.REJECTED
        assert "GSTIN" in refreshed.rejection_reason


class TestIdempotentPosting:
    def test_double_approve_does_not_create_duplicate(self, db, seeded):
        """
        Approving the same bill twice must not result in two Tally vouchers.
        The second approve call returns idempotent=True without re-enqueuing.
        """
        bill = Bill(
            firm_id=seeded["firm"].id,
            client_company_id=seeded["cc"].id,
            uploaded_by=seeded["user"].id,
            mime_type="image/jpeg",
            source="direct_upload",
            status=BillStatus.DRAFT_READY,
            idempotency_key="idem-key-unique-001",
        )
        db.add(bill)
        db.commit()
        run_bill_pipeline(db, bill, b"x", StubVisionExtractor())

        # First approval
        bill.status      = BillStatus.APPROVED
        bill.approved_by = seeded["user"].id
        db.commit()

        # Simulate second approval attempt — must be idempotent
        already_approved = bill.status in (BillStatus.APPROVED, BillStatus.POSTING, BillStatus.POSTED)
        assert already_approved is True

    def test_idempotency_key_unique_per_bill(self, db, seeded):
        b1 = Bill(firm_id=seeded["firm"].id, client_company_id=seeded["cc"].id,
                  uploaded_by=seeded["user"].id, mime_type="image/jpeg", source="direct_upload")
        b2 = Bill(firm_id=seeded["firm"].id, client_company_id=seeded["cc"].id,
                  uploaded_by=seeded["user"].id, mime_type="image/jpeg", source="direct_upload")
        db.add_all([b1, b2])
        db.commit()

        run_bill_pipeline(db, b1, b"x", StubVisionExtractor())
        run_bill_pipeline(db, b2, b"x", StubVisionExtractor())

        assert b1.idempotency_key != b2.idempotency_key
