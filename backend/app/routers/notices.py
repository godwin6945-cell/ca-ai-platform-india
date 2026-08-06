from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db, log_security_event
from app.models import User, UserRole, AuditLog
from app.dependencies import get_current_user, require_roles
from app.notice_models import ScrutinyNotice, NoticeStatus
from app.notice_service import analyze_scrutiny_notice_file, generate_notice_draft_reply

router = APIRouter(prefix="/api/notices", tags=["Notice Drafting – Module D"])

class EditDraftRequest(BaseModel):
    draft_reply_text: str

# ──────────────────────────────────────────────────────────────────────────────
# FR-15 & FR-17: Upload Scrutiny Notice & Generate AI Draft
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_scrutiny_notice(
    client_company_id: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin"])),
    db: Session = Depends(get_db)
):
    file_bytes = await file.read()
    analysis = analyze_scrutiny_notice_file(file_bytes, file.filename)

    notice = ScrutinyNotice(
        firm_id=current_user.firm_id,
        client_company_id=client_company_id,
        uploaded_by=current_user.id,
        notice_type=analysis["notice_type"],
        assessment_year=analysis["assessment_year"],
        issues_raised=analysis["issues_raised"],
        original_filename=file.filename,
        storage_ref=f"local/notices/{current_user.firm_id}/{file.filename}",
        is_ai_generated=True,
        status=NoticeStatus.PENDING_ANALYSIS
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)

    # Generate AI draft reply
    notice = generate_notice_draft_reply(notice, db)

    return {
        "notice_id": notice.id,
        "status": notice.status,
        "notice_type": notice.notice_type,
        "assessment_year": notice.assessment_year,
        "is_ai_generated": notice.is_ai_generated,
        "message": "Scrutiny notice analyzed and AI draft reply generated (pending Partner sign-off)."
    }

# ──────────────────────────────────────────────────────────────────────────────
# Get Notices List & Single Notice Detail
# ──────────────────────────────────────────────────────────────────────────────
@router.get("")
def list_notices(
    client_company_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(ScrutinyNotice).filter(ScrutinyNotice.firm_id == current_user.firm_id)
    if client_company_id:
        query = query.filter(ScrutinyNotice.client_company_id == client_company_id)
    notices = query.order_by(ScrutinyNotice.created_at.desc()).all()
    return {"notices": notices, "count": len(notices)}

@router.get("/{notice_id}")
def get_notice_detail(
    notice_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notice = db.query(ScrutinyNotice).filter(
        ScrutinyNotice.id == notice_id,
        ScrutinyNotice.firm_id == current_user.firm_id
    ).first()
    if not notice:
        raise HTTPException(status_code=404, detail="Scrutiny notice not found.")
    return notice

# ──────────────────────────────────────────────────────────────────────────────
# Edit Draft Reply (Staff Accountant / CA edit)
# ──────────────────────────────────────────────────────────────────────────────
@router.put("/{notice_id}/edit-draft")
def edit_draft_reply(
    notice_id: str,
    payload: EditDraftRequest,
    current_user: User = Depends(require_roles(["partner", "staff"])),
    db: Session = Depends(get_db)
):
    notice = db.query(ScrutinyNotice).filter(
        ScrutinyNotice.id == notice_id,
        ScrutinyNotice.firm_id == current_user.firm_id
    ).first()
    if not notice:
        raise HTTPException(status_code=404, detail="Scrutiny notice not found.")

    if notice.status == NoticeStatus.APPROVED_READY_TO_SEND:
        raise HTTPException(status_code=409, detail="Cannot edit a draft reply that has already been signed off by Partner.")

    notice.draft_reply_text = payload.draft_reply_text
    db.commit()
    return {"notice_id": notice.id, "status": notice.status, "message": "Draft reply text updated successfully."}

# ──────────────────────────────────────────────────────────────────────────────
# FR-17 & FR-18: Partner / Principal CA Sign-Off Gate
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/{notice_id}/sign-off")
def partner_sign_off_notice(
    notice_id: str,
    current_user: User = Depends(require_roles(["partner"])),  # STRICT PARTNER GATE
    db: Session = Depends(get_db)
):
    notice = db.query(ScrutinyNotice).filter(
        ScrutinyNotice.id == notice_id,
        ScrutinyNotice.firm_id == current_user.firm_id
    ).first()
    if not notice:
        raise HTTPException(status_code=404, detail="Scrutiny notice not found.")

    if notice.status == NoticeStatus.APPROVED_READY_TO_SEND:
        return {
            "notice_id": notice.id,
            "status": notice.status,
            "message": "Notice reply has already been signed off.",
            "idempotent": True
        }

    # Execute Sign-off
    now = datetime.now(timezone.utc)
    notice.status = NoticeStatus.APPROVED_READY_TO_SEND
    notice.approved_by = current_user.id
    notice.approved_at = now

    # FR-18 Log approval action to AuditLog
    audit_entry = AuditLog(
        firm_id=notice.firm_id,
        client_company_id=notice.client_company_id,
        input_ref=f"notice:{notice.id}",
        output_ref=f"signed_reply:{notice.id}",
        confidence_score=0.98,
        model_version="notice-draft-v1.0",
        human_decision="partner_signoff_approved",
        decided_by=current_user.id,
        details={
            "notice_type": notice.notice_type,
            "assessment_year": notice.assessment_year,
            "partner_id": current_user.id,
            "partner_email": current_user.email,
            "signed_at": now.isoformat()
        }
    )
    db.add(audit_entry)
    db.commit()

    return {
        "notice_id": notice.id,
        "status": notice.status,
        "approved_by": current_user.id,
        "approved_at": now.isoformat(),
        "message": "Notice reply successfully signed off by Partner. Ready to send."
    }
