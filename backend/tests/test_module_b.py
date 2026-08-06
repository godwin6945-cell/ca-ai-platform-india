import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole, ClientCompany
from app.gst_models import Gstr2bEntry, PurchaseRegisterEntry, GstReconciliationMatch, ReconMatchStatus
from app.gst.reconciler import compute_match_score, reconcile_batch, normalize_inv_number, string_similarity

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture(scope="module")
def db_engine():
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

def test_invoice_normalization():
    assert normalize_inv_number("INV/2026/00423") == "INV202600423"
    assert normalize_inv_number("INV-2026-00423") == "INV202600423"
    assert normalize_inv_number("inv 2026 423") == "INV2026423"

def test_fuzzy_match_near_miss_amount():
    gstr = Gstr2bEntry(
        gstin="29AABCU9603R1ZX",
        supplier_name="Reliance Industries Ltd",
        invoice_number="INV-2026-00423",
        invoice_date="2026-07-15",
        taxable_value=100000.0,
        total_amount=118000.0
    )
    pur = PurchaseRegisterEntry(
        supplier_gstin="29AABCU9603R1ZX",
        supplier_name="Reliance Industries Ltd",
        voucher_number="INV/2026/00423",
        voucher_date="2026-07-15",
        taxable_value=100000.0,
        total_amount=118000.75  # ₹0.75 rounding difference
    )

    score, status, disc = compute_match_score(gstr, pur, amount_tolerance=1.0, date_tolerance_days=3)
    assert status == ReconMatchStatus.MATCHED
    assert score >= 0.88

def test_fuzzy_match_gstin_typo():
    gstr = Gstr2bEntry(
        gstin="29AABCU9603R1ZX",
        supplier_name="Reliance Industries",
        invoice_number="INV-423",
        invoice_date="2026-07-15",
        taxable_value=100000.0,
        total_amount=118000.0
    )
    pur = PurchaseRegisterEntry(
        supplier_gstin="29AABCU9603R1ZY",  # One character typo
        supplier_name="Reliance Industries",
        voucher_number="INV-423",
        voucher_date="2026-07-15",
        taxable_value=100000.0,
        total_amount=118000.0
    )

    score, status, disc = compute_match_score(gstr, pur)
    assert "gstin" in disc
    assert score > 0.90


def test_reconcile_batch_execution(db):
    firm = Firm(name="GST Test Firm")
    db.add(firm)
    db.flush()

    cc = ClientCompany(firm_id=firm.id, name="Client Co A")
    db.add(cc)
    db.flush()

    gstr1 = Gstr2bEntry(
        firm_id=firm.id, client_company_id=cc.id,
        gstin="29AABCU9603R1ZX", supplier_name="Vendor A",
        invoice_number="INV-101", invoice_date="2026-07-01",
        taxable_value=1000.0, total_amount=1180.0, filing_period="072026"
    )
    gstr2 = Gstr2bEntry(
        firm_id=firm.id, client_company_id=cc.id,
        gstin="27AAACS3840C1Z9", supplier_name="Vendor B",
        invoice_number="INV-202", invoice_date="2026-07-02",
        taxable_value=5000.0, total_amount=5900.0, filing_period="072026"
    )
    db.add_all([gstr1, gstr2])

    pur1 = PurchaseRegisterEntry(
        firm_id=firm.id, client_company_id=cc.id,
        supplier_gstin="29AABCU9603R1ZX", supplier_name="Vendor A",
        voucher_number="INV-101", voucher_date="2026-07-01",
        taxable_value=1000.0, total_amount=1180.0
    )
    pur2 = PurchaseRegisterEntry(
        firm_id=firm.id, client_company_id=cc.id,
        supplier_gstin="27AAACS3840C1Z9", supplier_name="Vendor B",
        voucher_number="INV-202", voucher_date="2026-07-02",
        taxable_value=5000.0, total_amount=5000.0  # Mismatched amount
    )
    db.add_all([pur1, pur2])
    db.commit()

    results = reconcile_batch([gstr1, gstr2], [pur1, pur2])
    assert len(results) == 2

    # First item matched exactly
    match1 = next(r for r in results if r["gstr2b_entry_id"] == gstr1.id)
    assert match1["status"] == ReconMatchStatus.MATCHED

    # Second item mismatched due to amount
    match2 = next(r for r in results if r["gstr2b_entry_id"] == gstr2.id)
    assert match2["status"] in (ReconMatchStatus.MISMATCHED, ReconMatchStatus.PARTIALLY_MATCHED)
    assert match2["followup_draft"] is not None
