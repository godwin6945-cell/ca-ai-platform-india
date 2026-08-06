import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from app.config import settings

logger = logging.getLogger(__name__)

# Standard engine & sessionmaker
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """FastAPI dependency yielding database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def log_security_event(db: Session, event_type: str, description: str, firm_id: str = None, user_id: str = None, target_firm_id: str = None):
    """
    Log security events and cross-tenant access attempts.
    Triggers a security alert hook (logged for now).
    """
    from app.models import SecurityEvent
    alert_msg = f"[SECURITY ALERT] {event_type.upper()}: {description} (Firm: {firm_id}, User: {user_id}, Target Firm: {target_firm_id})"
    logger.warning(alert_msg)
    print(alert_msg)

    sec_event = SecurityEvent(
        firm_id=firm_id,
        user_id=user_id,
        event_type=event_type,
        description=description,
        target_firm_id=target_firm_id
    )
    db.add(sec_event)
    db.commit()
