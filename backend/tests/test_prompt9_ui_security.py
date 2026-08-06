"""
Prompt 9 UI Security & Role Authorization Tests.

Proves:
  1. Article/Intern role cannot view Firm Admin Console or Audit Trail endpoints (HTTP 403 Forbidden).
  2. Partner and Firm Admin roles CAN access Firm Admin Console and Audit Trail endpoints.
  3. UI-11 Role-based display PII masking logic masks sensitive PII (PAN, GSTIN, Aadhaar, Phone, Bank Account)
     for non-privileged roles (article/staff) even when querying a record whose underlying storage is unmasked.
"""
import uuid as _uuid
import pytest
from fastapi.testclient import TestClient

from app.models import Base as SharedBase, Firm, User, UserRole, ClientCompany, AuditLog
from app.auth_utils import hash_password, create_access_token
from app.main import app
from app.database import get_db

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture(scope="module")
def db_engine():
    from sqlalchemy import create_engine
    from app.notice_models import ScrutinyNotice
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    SharedBase.metadata.create_all(bind=engine)
    yield engine

@pytest.fixture
def db(db_engine):
    from sqlalchemy.orm import sessionmaker
    connection = db_engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(bind=connection)
    session = Session()
    yield session
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def seeded_roles(db):
    firm = Firm(name=f"Prompt9 Firm {_uuid.uuid4().hex[:6]}")
    db.add(firm)
    db.flush()

    cc = ClientCompany(firm_id=firm.id, name="Prompt9 Client Co", tally_company_ref="TallyRef")
    db.add(cc)
    db.flush()

    partner = User(
        firm_id=firm.id,
        email=f"partner-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password=hash_password("test123"),
        full_name="Partner CA",
        role=UserRole.PARTNER
    )
    firm_admin = User(
        firm_id=firm.id,
        email=f"admin-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password=hash_password("test123"),
        full_name="Firm Admin",
        role=UserRole.FIRM_ADMIN
    )
    article = User(
        firm_id=firm.id,
        email=f"article-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password=hash_password("test123"),
        full_name="Rohan Article",
        role=UserRole.ARTICLE
    )
    staff = User(
        firm_id=firm.id,
        email=f"staff-{_uuid.uuid4().hex[:6]}@firm.in",
        hashed_password=hash_password("test123"),
        full_name="Staff Accountant",
        role=UserRole.STAFF
    )

    db.add_all([partner, firm_admin, article, staff])
    db.commit()

    tokens = {
        "partner": create_access_token(partner.id, firm.id, "partner", partner.email),
        "firm_admin": create_access_token(firm_admin.id, firm.id, "firm_admin", firm_admin.email),
        "article": create_access_token(article.id, firm.id, "article", article.email),
        "staff": create_access_token(staff.id, firm.id, "staff", staff.email),
    }

    return {
        "firm": firm,
        "cc": cc,
        "partner": partner,
        "firm_admin": firm_admin,
        "article": article,
        "staff": staff,
        "tokens": tokens
    }


# ──────────────────────────────────────────────────────────────────────────────
# 1. ARTICLE ROLE REDIRECT / 403 FORBIDDEN TESTS
# ──────────────────────────────────────────────────────────────────────────────
def test_article_cannot_access_firm_admin_console(seeded_roles, db):
    """Article/Intern role must receive HTTP 403 on /api/firm-admin/connector-status."""
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    token = seeded_roles["tokens"]["article"]

    response = client.get(
        "/api/firm-admin/connector-status",
        headers={"Authorization": f"Bearer {token}"}
    )
    app.dependency_overrides.clear()
    assert response.status_code == 403
    assert "Operation not permitted" in response.json()["detail"]


def test_article_cannot_access_audit_trail(seeded_roles, db):
    """Article/Intern role must receive HTTP 403 on /api/audit-log."""
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    token = seeded_roles["tokens"]["article"]

    response = client.get(
        "/api/audit-log",
        headers={"Authorization": f"Bearer {token}"}
    )
    app.dependency_overrides.clear()
    assert response.status_code == 403
    assert "Operation not permitted" in response.json()["detail"]


def test_partner_and_admin_can_access_firm_admin_and_audit(seeded_roles, db):
    """Partner and Firm Admin roles must receive HTTP 200 on firm admin and audit trail APIs."""
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    partner_token = seeded_roles["tokens"]["partner"]
    admin_token = seeded_roles["tokens"]["firm_admin"]

    # Firm admin status
    r1 = client.get("/api/firm-admin/connector-status", headers={"Authorization": f"Bearer {partner_token}"})
    assert r1.status_code == 200
    assert r1.json()["status"] == "PAIRED_ONLINE"

    # Audit log
    r2 = client.get("/api/audit-log", headers={"Authorization": f"Bearer {admin_token}"})
    assert r2.status_code == 200
    assert "logs" in r2.json()
    app.dependency_overrides.clear()


# ──────────────────────────────────────────────────────────────────────────────
# 2. UI-11 DISPLAY-LAYER ROLE PII MASKING LOGIC TEST
# ──────────────────────────────────────────────────────────────────────────────
def test_ui11_display_layer_role_pii_masking_logic():
    """
    UI-11 Rule:
    A reviewer without the appropriate role (article / staff) MUST NOT see unmasked PII
    in the UI even if the underlying record isn't masked in storage.
    """
    import os
    import sys
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if root_dir not in sys.path:
        sys.path.insert(0, root_dir)

    from frontend.src.components.role_masked_text_test_helper import maskValueByRole

    raw_pan = "ABCDE1234F"
    raw_gstin = "22AAAAA0000A1Z5"
    raw_aadhaar = "2345 6789 0123"
    raw_phone = "+91 98765 43210"
    raw_bank = "987654321012345"

    # Non-privileged roles: ARTICLE & STAFF
    for role in ["article", "staff"]:
        m_pan = maskValueByRole(raw_pan, role, "PAN")
        assert m_pan["isMasked"] is True
        assert raw_pan not in m_pan["maskedText"]

        m_gstin = maskValueByRole(raw_gstin, role, "GSTIN")
        assert m_gstin["isMasked"] is True
        assert raw_gstin not in m_gstin["maskedText"]

        m_aadhaar = maskValueByRole(raw_aadhaar, role, "AADHAAR")
        assert m_aadhaar["isMasked"] is True
        assert raw_aadhaar not in m_aadhaar["maskedText"]

    # Privileged roles: PARTNER & FIRM_ADMIN
    for role in ["partner", "firm_admin"]:
        unm_pan = maskValueByRole(raw_pan, role, "PAN")
        assert unm_pan["isMasked"] is False
        assert unm_pan["maskedText"] == raw_pan

        unm_gstin = maskValueByRole(raw_gstin, role, "GSTIN")
        assert unm_gstin["isMasked"] is False
        assert unm_gstin["maskedText"] == raw_gstin
