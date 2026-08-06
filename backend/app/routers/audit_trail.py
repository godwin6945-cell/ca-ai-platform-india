"""
UI-6 Audit Trail Backend Router.
Searchable, filterable audit log query and CSV export.
Restricted to partner and firm_admin roles.
"""
import io
import csv
from typing import Optional, List, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, AuditLog
from app.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/api/audit-log", tags=["Audit Trail — UI-6"])


@router.get("", status_code=status.HTTP_200_OK)
def search_audit_log(
    module: Optional[str] = Query(None, description="Module filter: voucher, gst_match, rag_answer, notice_reply"),
    decided_by: Optional[str] = Query(None, description="Filter by approving user ID"),
    min_confidence: Optional[float] = Query(None, description="Filter minimum confidence score"),
    current_user: User = Depends(require_roles(["partner", "firm_admin"])),
    db: Session = Depends(get_db)
):
    """
    UI-6 Audit Trail search/filter endpoint over immutable audit_log table.
    Restricted to Partner / Principal CA and Firm Admin roles.
    """
    query = db.query(AuditLog).filter(AuditLog.firm_id == current_user.firm_id)

    if module:
        # Match input_ref / output_ref prefixes
        query = query.filter(
            (AuditLog.input_ref.like(f"{module}%")) | (AuditLog.output_ref.like(f"{module}%"))
        )
    if decided_by:
        query = query.filter(AuditLog.decided_by == decided_by)
    if min_confidence is not None:
        query = query.filter(AuditLog.confidence_score >= min_confidence)

    records = query.order_by(AuditLog.created_at.desc()).all()

    logs = []
    for r in records:
        decided_by_user = db.query(User).filter(User.id == r.decided_by).first() if r.decided_by else None
        logs.append({
            "id": r.id,
            "firm_id": r.firm_id,
            "client_company_id": r.client_company_id,
            "input_ref": r.input_ref,
            "output_ref": r.output_ref,
            "confidence_score": r.confidence_score,
            "model_version": r.model_version,
            "human_decision": r.human_decision,
            "decided_by_user_id": r.decided_by,
            "decided_by_name": decided_by_user.full_name if decided_by_user else "System",
            "details": r.details or {},
            "created_at": r.created_at.isoformat()
        })

    return {
        "total_count": len(logs),
        "logs": logs
    }


@router.get("/export-csv")
def export_audit_log_csv(
    module: Optional[str] = None,
    current_user: User = Depends(require_roles(["partner", "firm_admin"])),
    db: Session = Depends(get_db)
):
    """
    Export audit log to CSV file format.
    """
    query = db.query(AuditLog).filter(AuditLog.firm_id == current_user.firm_id)
    if module:
        query = query.filter(
            (AuditLog.input_ref.like(f"{module}%")) | (AuditLog.output_ref.like(f"{module}%"))
        )

    records = query.order_by(AuditLog.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow([
        "Audit Log ID", "Timestamp", "Firm ID", "Input Ref", "Output Ref",
        "Confidence Score", "Model Version", "Human Decision", "Decided By User ID"
    ])

    for r in records:
        writer.writerow([
            r.id,
            r.created_at.isoformat(),
            r.firm_id,
            r.input_ref,
            r.output_ref,
            r.confidence_score or "",
            r.model_version,
            r.human_decision,
            r.decided_by or ""
        ])

    output.seek(0)
    filename = f"audit_log_{current_user.firm_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode('utf-8')),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
