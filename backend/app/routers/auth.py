from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db, log_security_event
from app.models import Firm, User, UserRole, ClientCompany
from app.schemas import UserRegister, UserLogin, TokenResponse, UserResponse
from app.auth_utils import hash_password, verify_password, create_access_token
from app.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    # Check if email exists
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists."
        )
    
    # Create new Firm
    new_firm = Firm(name=payload.firm_name)
    db.add(new_firm)
    db.flush()

    # Create Initial User
    new_user = User(
        firm_id=new_firm.id,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole(payload.role.value)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    role_str = str(new_user.role.value if hasattr(new_user.role, 'value') else new_user.role)
    token = create_access_token(
        user_id=new_user.id,
        firm_id=new_user.firm_id,
        role=role_str,
        email=new_user.email
    )

    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(new_user)
    )

@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        log_security_event(
            db=db,
            event_type="auth_failure",
            description=f"Failed login attempt for email {payload.email}"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    role_str = str(user.role.value if hasattr(user.role, 'value') else user.role)
    token = create_access_token(
        user_id=user.id,
        firm_id=user.firm_id,
        role=role_str,
        email=user.email
    )

    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user)
    )

@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)

# Example Role Restricted Endpoint for Firm Admins & Partners
@router.get("/firm-admin-only", dependencies=[Depends(require_roles(["partner", "firm_admin"]))])
def firm_admin_only_endpoint(current_user: User = Depends(get_current_user)):
    return {
        "message": "Access granted to Firm Admin Console data.",
        "user_id": current_user.id,
        "firm_id": current_user.firm_id
    }
