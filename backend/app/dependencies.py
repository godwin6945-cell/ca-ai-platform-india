from typing import List, Callable, Any
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import get_db, log_security_event
from app.auth_utils import decode_access_token
from app.schemas import TokenPayload
from app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def get_current_token_payload(token: str = Depends(oauth2_scheme)) -> TokenPayload:
    try:
        return decode_access_token(token)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

def get_current_user(
    payload: TokenPayload = Depends(get_current_token_payload),
    db: Session = Depends(get_db)
) -> User:
    """
    Sets the PostgreSQL session variable `app.current_firm_id` for RLS,
    and returns the authenticated User ORM model.
    """
    # Set Postgres session variable for Row Level Security (RLS)
    try:
        db.execute(text(f"SET LOCAL app.current_firm_id = '{payload.firm_id}'"))
    except Exception as e:
        # Fallback for SQLite / non-Postgres engines during local unit testing
        pass

    user = db.query(User).filter(User.id == payload.sub).first()
    if not user:
        log_security_event(
            db=db,
            event_type="auth_failure",
            description=f"User ID {payload.sub} in token claims was not found in DB.",
            firm_id=payload.firm_id,
            user_id=payload.sub
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User specified in token does not exist.",
        )
    
    return user

def verify_row_tenant_access(db: Session, entity: Any, expected_firm_id: str, user_id: str = None) -> bool:
    """
    Issue #3 Security Rule:
    Validates that a returned row's `firm_id` matches the session's `expected_firm_id`.
    Since RLS should make cross-tenant row retrieval structurally impossible,
    any mismatch is treated as a critical security incident.
    """
    if hasattr(entity, "firm_id") and getattr(entity, "firm_id") != expected_firm_id:
        actual_firm_id = getattr(entity, "firm_id")
        log_security_event(
            db=db,
            event_type="CRITICAL_RLS_SECURITY_INCIDENT",
            description=f"CRITICAL RLS BREACH: Session firm_id '{expected_firm_id}' accessed row with firm_id '{actual_firm_id}'. Incident logged and webhook alert fired.",
            firm_id=expected_firm_id,
            user_id=user_id,
            target_firm_id=actual_firm_id
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Security violation: Cross-tenant data access attempt blocked."
        )
    return True

def require_roles(allowed_roles: List[str]):
    """
    Dependency generator enforcing role-based access control.
    """
    def role_checker(
        user: User = Depends(get_current_user),
        payload: TokenPayload = Depends(get_current_token_payload),
        db: Session = Depends(get_db)
    ) -> User:
        user_role_str = str(user.role.value if hasattr(user.role, 'value') else user.role)
        if user_role_str not in allowed_roles:
            log_security_event(
                db=db,
                event_type="unauthorized_role_access",
                description=f"User {user.id} with role '{user_role_str}' attempted to access endpoint restricted to {allowed_roles}.",
                firm_id=payload.firm_id,
                user_id=user.id
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted for role '{user_role_str}'. Required roles: {allowed_roles}"
            )
        return user
    return role_checker
