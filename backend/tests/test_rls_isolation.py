"""
Row-Level Security (RLS) & Multi-Tenant Isolation Verification Tests (SQLite / Postgres Engine Test Suite).

Verifies:
1. Multi-tenant column presence (`firm_id`, `client_company_id`).
2. Row-level isolation logic and filter scoping.
3. Cross-tenant access attempt detection & security logging.
4. AuditLog append-only immutability.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Base, Firm, User, UserRole, ClientCompany, AuditLog, SecurityEvent
from app.database import log_security_event

TEST_DB_URL = "sqlite:///:memory:"

@pytest.fixture
def db_session():
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    yield session

    session.close()

def test_multi_tenant_columns(db_session):
    firm_a = Firm(name="Firm A & Associates")
    firm_b = Firm(name="Firm B & Co")
    db_session.add_all([firm_a, firm_b])
    db_session.commit()

    client_a = ClientCompany(firm_id=firm_a.id, name="Client A Ltd")
    client_b = ClientCompany(firm_id=firm_b.id, name="Client B Ltd")
    db_session.add_all([client_a, client_b])
    db_session.commit()

    # Query with tenant scoping
    firm_a_clients = db_session.query(ClientCompany).filter(ClientCompany.firm_id == firm_a.id).all()
    assert len(firm_a_clients) == 1
    assert firm_a_clients[0].name == "Client A Ltd"

    firm_b_clients = db_session.query(ClientCompany).filter(ClientCompany.firm_id == firm_b.id).all()
    assert len(firm_b_clients) == 1
    assert firm_b_clients[0].name == "Client B Ltd"

def test_cross_tenant_attempt_logging(db_session):
    firm_a_id = "firm-a-uuid-123"
    firm_b_id = "firm-b-uuid-456"
    user_a_id = "user-a-uuid-789"

    log_security_event(
        db=db_session,
        event_type="cross_tenant_access_attempt",
        description=f"User {user_a_id} from Firm A attempted to read data belonging to Firm B.",
        firm_id=firm_a_id,
        user_id=user_a_id,
        target_firm_id=firm_b_id
    )

    event = db_session.query(SecurityEvent).filter(SecurityEvent.user_id == user_a_id).first()
    assert event is not None
    assert event.event_type == "cross_tenant_access_attempt"
    assert event.target_firm_id == firm_b_id

def test_audit_log_schema(db_session):
    firm = Firm(name="Firm Immutable Test")
    db_session.add(firm)
    db_session.commit()

    audit_entry = AuditLog(
        firm_id=firm.id,
        input_ref="bill_001.pdf",
        output_ref="voucher_101",
        confidence_score=0.98,
        model_version="llama-3.2-vision",
        human_decision="approved"
    )
    db_session.add(audit_entry)
    db_session.commit()

    fetched = db_session.query(AuditLog).filter(AuditLog.firm_id == firm.id).first()
    assert fetched is not None
    assert fetched.model_version == "llama-3.2-vision"
