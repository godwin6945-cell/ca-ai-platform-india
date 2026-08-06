import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base as SharedBase, Firm, User, UserRole, AuditLog
from app.rag.engine import TaxRagEngine, RAG_CONFIDENCE_THRESHOLD
from app.rag.vector_store import CircularVectorStore
from app.auth_utils import hash_password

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

@pytest.fixture
def seeded(db):
    firm = Firm(name="RAG Test Firm")
    db.add(firm)
    db.flush()

    user = User(
        firm_id=firm.id,
        email="tax_staff@firm.in",
        hashed_password=hash_password("password123"),
        full_name="Tax Staff",
        role=UserRole.STAFF
    )
    db.add(user)
    db.commit()
    return {"firm": firm, "user": user}

def test_citation_presence_on_successful_answer(db, seeded):
    """FR-12: Every RAG answer must include a citation to the specific circular/section."""
    engine = TaxRagEngine()
    query = "What are the TDS guidelines for online gaming under section 194BA?"

    res = engine.answer_query(
        query_text=query,
        db=db,
        firm_id=seeded["firm"].id,
        user_id=seeded["user"].id
    )

    assert res["authoritative_source_found"] is True
    assert len(res["citations"]) > 0
    citation = res["citations"][0]
    assert citation["authority"] in ("CBDT", "CBIC", "MCA")
    assert "Circular No." in citation["circular_number"]
    assert "Section" in citation["section"]
    assert res["snapshot_id"] == "v2026.08.01"

def test_no_source_found_fallback(db, seeded):
    """FR-13: If no supporting source is found above confidence threshold, explicitly fail (no hallucinated answers)."""
    engine = TaxRagEngine()
    # Nonsense / ungrounded query
    query = "What is the tax rate on Quantum Teleportation in Crypton planet?"

    res = engine.answer_query(
        query_text=query,
        db=db,
        firm_id=seeded["firm"].id,
        user_id=seeded["user"].id
    )

    assert res["authoritative_source_found"] is False
    assert len(res["citations"]) == 0
    assert "No authoritative" in res["answer"]
    assert res["confidence_score"] < RAG_CONFIDENCE_THRESHOLD

def test_reproducibility_against_recorded_snapshot(db, seeded):
    """FR-14: Past answers must be reproducible against recorded index snapshot ID logged in AuditLog."""
    snapshot_v1 = "v2026.08.01"
    store = CircularVectorStore(snapshot_id=snapshot_v1)
    engine = TaxRagEngine(vector_store=store)

    query = "What is the time limit for claiming ITC under Section 16(4)?"

    res = engine.answer_query(
        query_text=query,
        db=db,
        firm_id=seeded["firm"].id,
        user_id=seeded["user"].id,
        snapshot_id_override=snapshot_v1
    )

    assert res["authoritative_source_found"] is True
    assert res["snapshot_id"] == snapshot_v1

    # Verify snapshot_id was recorded in AuditLog
    audit_entry = db.query(AuditLog).filter(
        AuditLog.firm_id == seeded["firm"].id,
        AuditLog.decided_by == seeded["user"].id
    ).first()

    assert audit_entry is not None
    assert audit_entry.details.get("snapshot_id") == snapshot_v1
