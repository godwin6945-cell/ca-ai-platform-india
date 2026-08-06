"""
Compliance & System Settings API Router — DPDP Act 2023 & NFR-Security Compliance.
Surfaces system security configuration, encryption standards, LLM vendor compliance status,
and consent management endpoints.
"""
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import settings
from app.models import User, ConsentRecord, ConsentPurpose
from app.dependencies import get_current_user, require_roles
from app.firm_settings import get_or_create_firm_settings, FirmSettings

router = APIRouter(prefix="/api/compliance", tags=["Compliance & Security Settings"])


class CreateConsentRequest(BaseModel):
    data_principal_id: str
    purpose: ConsentPurpose
    language_code: str = "en"
    consent_text_hash: Optional[str] = None


@router.get("/system-settings", status_code=status.HTTP_200_OK)
def get_system_compliance_settings(
    current_user: User = Depends(require_roles(["partner", "firm_admin"])),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Returns system compliance settings, encryption algorithms, region compliance,
    and firm-level LLM vendor contract confirmation flags.
    Accessible only to Partner / Principal CA and Firm Admin roles.
    """
    firm_st = get_or_create_firm_settings(db, current_user.firm_id)

    # Check LLM vendor compliance rule: contract clause OR self-hosted
    llm_vendor_compliant = (
        firm_st.llm_vendor_no_training_confirmed or
        firm_st.llm_is_self_hosted or
        settings.LLM_VENDOR_NO_TRAINING_CLAUSE or
        settings.LLM_SELF_HOSTED
    )

    return {
        "dpdp_compliance": {
            "region": settings.DEPLOY_REGION,
            "region_approved_india": settings.DEPLOY_REGION in ["ap-south-1", "asia-south1", "asia-south2"],
            "llm_vendor_no_training_clause": settings.LLM_VENDOR_NO_TRAINING_CLAUSE or firm_st.llm_vendor_no_training_confirmed,
            "llm_is_self_hosted": settings.LLM_SELF_HOSTED or firm_st.llm_is_self_hosted,
            "llm_vendor_compliant": llm_vendor_compliant,
            "consent_tracking_enabled": True
        },
        "encryption": {
            "in_transit": settings.TLS_MIN_VERSION,
            "at_rest": settings.ENCRYPTION_AT_REST_ALGORITHM
        },
        "rate_limiting": {
            "rate_limit_per_minute": settings.RATE_LIMIT_PER_MINUTE
        },
        "firm_settings": {
            "confidence_threshold": firm_st.confidence_threshold,
            "fallback_to_staff_accountant": firm_st.fallback_to_staff_accountant,
            "alert_on_cross_tenant": firm_st.alert_on_cross_tenant
        }
    }


@router.post("/consent", status_code=status.HTTP_201_CREATED)
def record_consent(
    payload: CreateConsentRequest,
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin"])),
    db: Session = Depends(get_db)
):
    """
    Record a new data principal consent under DPDP Act 2023 Section 5.4.
    """
    record = ConsentRecord(
        firm_id=current_user.firm_id,
        data_principal_id=payload.data_principal_id,
        purpose=payload.purpose,
        language_code=payload.language_code,
        consent_text_hash=payload.consent_text_hash,
        is_active=True
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "status": "success",
        "consent_id": record.id,
        "message": f"Consent recorded for data principal '{payload.data_principal_id}' for purpose '{payload.purpose}'."
    }


@router.get("/consents")
def list_consents(
    data_principal_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List consent records for current firm."""
    query = db.query(ConsentRecord).filter(ConsentRecord.firm_id == current_user.firm_id)
    if data_principal_id:
        query = query.filter(ConsentRecord.data_principal_id == data_principal_id)
    records = query.all()
    return {
        "consents": [
            {
                "id": r.id,
                "data_principal_id": r.data_principal_id,
                "purpose": r.purpose.value if hasattr(r.purpose, 'value') else r.purpose,
                "language_code": r.language_code,
                "is_active": r.is_active,
                "granted_at": r.granted_at.isoformat()
            } for r in records
        ]
    }
