"""
Account Aggregator (AA) & Bank Reconciliation Router — Module E & UI-7.

Endpoints:
  • POST /api/bank/consent-request          Initiates AA consent request
  • POST /api/bank/revoke-consent/{id}      One-tap consent revocation (UI-7 action)
  • GET /api/bank/consents                  List client consents for UI-7 workspace
  • POST /api/bank/fetch-data/{id}          Triggers AA data pull (enforces FR-21 revocation halt)
  • GET /api/bank/reconciliation/{cc_id}    Returns bank vs GST turnover reconciliation (FR-22)
  • GET /api/bank/anomalies/{cc_id}         Returns bank anomaly flags (FR-23)
"""
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db, log_security_event
from app.models import User
from app.bank_models import (
    AAConsentArtifact, AAConsentStatus, BankStatementBatch,
    BankGstReconciliation, BankAnomalyFlag
)
from app.bank.aa_provider import MockAAProvider, ConsentRevokedException, ConsentExpiredException
from app.bank.reconciler import reconcile_bank_against_gst, detect_bank_anomalies
from app.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/api/bank", tags=["Account Aggregator & Bank Recon — Module E"])


class CreateConsentHandleRequest(BaseModel):
    client_company_id: str
    data_principal_id: str
    validity_days: int = 365
    data_types: List[str] = ["PROFILE", "SUMMARY", "TRANSACTIONS"]


class RevokeConsentRequest(BaseModel):
    revocation_reason: Optional[str] = "Revoked by End Client via UI-7 Consent Management"


class FetchBankDataRequest(BaseModel):
    period_start: str = "2026-07-01"
    period_end: str = "2026-07-31"


@router.post("/consent-request", status_code=status.HTTP_201_CREATED)
def create_aa_consent_handle(
    payload: CreateConsentHandleRequest,
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin", "client"])),
    db: Session = Depends(get_db)
):
    """
    FR-19: Requests bank data through a licensed Account Aggregator intermediary (Setu/Finvu/Anumati).
    """
    provider = MockAAProvider()
    valid_until = datetime.now(timezone.utc) + timedelta(days=payload.validity_days)

    handle_info = provider.create_consent_request(
        firm_id=current_user.firm_id,
        client_company_id=payload.client_company_id,
        data_principal_id=payload.data_principal_id,
        valid_until=valid_until,
        data_types=payload.data_types
    )

    artifact = AAConsentArtifact(
        firm_id=current_user.firm_id,
        client_company_id=payload.client_company_id,
        consent_artifact_id=handle_info["consent_artifact_id"],
        aa_provider_name=handle_info["aa_provider_name"],
        data_principal_id=payload.data_principal_id,
        status=AAConsentStatus.ACTIVE,
        requested_data_types=payload.data_types,
        valid_until=valid_until
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)

    return {
        "status": "success",
        "consent_artifact_id": artifact.consent_artifact_id,
        "consent_handle_url": handle_info["consent_handle_url"],
        "message": f"AA consent request handle created via {artifact.aa_provider_name}."
    }


@router.post("/revoke-consent/{consent_artifact_id}")
def revoke_aa_consent(
    consent_artifact_id: str,
    payload: Optional[RevokeConsentRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-21 & UI-7: One-tap consent revocation.
    Immediately marks status as REVOKED and halts all subsequent automated data pulls.
    """
    artifact = db.query(AAConsentArtifact).filter(
        AAConsentArtifact.consent_artifact_id == consent_artifact_id,
        AAConsentArtifact.firm_id == current_user.firm_id
    ).first()

    if not artifact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent artifact not found.")

    artifact.status = AAConsentStatus.REVOKED
    artifact.revoked_at = datetime.now(timezone.utc)
    db.commit()

    log_security_event(
        db=db,
        event_type="AA_CONSENT_REVOKED_BY_USER",
        description=f"Consent artifact '{consent_artifact_id}' REVOKED by user '{current_user.email}' via UI-7.",
        firm_id=current_user.firm_id,
        user_id=current_user.id
    )

    return {
        "status": "success",
        "consent_artifact_id": artifact.consent_artifact_id,
        "new_status": artifact.status.value,
        "message": "Consent successfully REVOKED. Automated data pulls halted immediately."
    }


@router.get("/consents")
def list_aa_consents(
    client_company_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    UI-7 Screen Data Source: List plain-language AA consents and current status.
    """
    query = db.query(AAConsentArtifact).filter(AAConsentArtifact.firm_id == current_user.firm_id)
    if client_company_id:
        query = query.filter(AAConsentArtifact.client_company_id == client_company_id)

    records = query.all()
    return {
        "consents": [
            {
                "id": r.id,
                "consent_artifact_id": r.consent_artifact_id,
                "aa_provider_name": r.aa_provider_name,
                "data_principal_id": r.data_principal_id,
                "status": r.status.value,
                "requested_data_types": r.requested_data_types,
                "valid_until": r.valid_until.isoformat(),
                "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
                "created_at": r.created_at.isoformat()
            } for r in records
        ]
    }


@router.post("/fetch-data/{consent_artifact_id}")
def fetch_bank_statement_data(
    consent_artifact_id: str,
    payload: FetchBankDataRequest,
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin"])),
    db: Session = Depends(get_db)
):
    """
    FR-19, FR-20, FR-21: Triggers AA data pull. Enforces FR-21 revocation guard.
    """
    artifact = db.query(AAConsentArtifact).filter(
        AAConsentArtifact.consent_artifact_id == consent_artifact_id,
        AAConsentArtifact.firm_id == current_user.firm_id
    ).first()

    if not artifact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent artifact not found.")

    provider = MockAAProvider()

    try:
        batch = provider.fetch_and_ingest_bank_data(
            consent_artifact=artifact,
            period_start=payload.period_start,
            period_end=payload.period_end,
            db=db
        )
    except (ConsentRevokedException, ConsentExpiredException) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    # FR-22 & FR-23: Automatically trigger reconciliation & anomaly detection
    recon = reconcile_bank_against_gst(
        db=db,
        firm_id=current_user.firm_id,
        client_company_id=artifact.client_company_id,
        return_period="072026",
        declared_gst_turnover=12450000.00
    )

    anomalies = detect_bank_anomalies(db=db, batch=batch)

    return {
        "status": "success",
        "batch_id": batch.id,
        "consent_artifact_id": batch.consent_artifact_id,
        "account_number_masked": batch.account_number_masked,
        "transaction_count": batch.transaction_count,
        "total_credits": batch.total_credits,
        "reconciliation_status": recon.status.value,
        "anomalies_detected_count": len(anomalies),
        "message": f"Successfully ingested bank data linked to consent_artifact_id '{batch.consent_artifact_id}'."
    }


@router.get("/reconciliation/{client_company_id}")
def get_bank_gst_reconciliation(
    client_company_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """FR-22: Returns bank vs GST turnover reconciliation grid data."""
    recons = db.query(BankGstReconciliation).filter(
        BankGstReconciliation.firm_id == current_user.firm_id,
        BankGstReconciliation.client_company_id == client_company_id
    ).order_by(BankGstReconciliation.reconciled_at.desc()).all()

    return {
        "reconciliations": [
            {
                "id": r.id,
                "return_period": r.return_period,
                "declared_gst_turnover": r.declared_gst_turnover,
                "actual_bank_cash_flow": r.actual_bank_cash_flow,
                "turnover_discrepancy": r.turnover_discrepancy,
                "status": r.status.value,
                "flagged_for_ca_review": r.flagged_for_ca_review,
                "notes": r.notes,
                "reconciled_at": r.reconciled_at.isoformat()
            } for r in recons
        ]
    }


@router.get("/anomalies/{client_company_id}")
def get_bank_anomalies(
    client_company_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """FR-23: Returns surfaced bank anomaly flags for CA review."""
    anomalies = db.query(BankAnomalyFlag).filter(
        BankAnomalyFlag.firm_id == current_user.firm_id,
        BankAnomalyFlag.client_company_id == client_company_id
    ).order_by(BankAnomalyFlag.flagged_at.desc()).all()

    return {
        "anomalies": [
            {
                "id": a.id,
                "batch_id": a.batch_id,
                "anomaly_type": a.anomaly_type.value,
                "severity": a.severity.value,
                "description": a.description,
                "affected_txns_json": a.affected_txns_json,
                "flagged_at": a.flagged_at.isoformat(),
                "resolved": a.resolved
            } for a in anomalies
        ]
    }
