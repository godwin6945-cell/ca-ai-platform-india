"""
Bill Router — FR-1 through FR-6.
Endpoints:
  POST /api/bills/upload            — FR-1 direct upload
  POST /api/bills/whatsapp-webhook  — FR-1 WhatsApp stub
  GET  /api/bills/{id}/status       — Polling endpoint (NFR-Perf-1)
  POST /api/bills/{id}/approve      — FR-5 human approval
  POST /api/bills/{id}/reject       — FR-5 rejection
"""
import io
import threading
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, Request, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db, log_security_event
from app.models import User, AuditLog
from app.bill_models import Bill, BillStatus
from app.bill_pipeline import run_bill_pipeline
from app.dependencies import get_current_user, require_roles

logger = logging.getLogger(__name__)

ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "application/pdf"}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024   # 10 MB

router = APIRouter(prefix="/api/bills", tags=["Bills – Module A"])


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _run_pipeline_thread(bill_id: str, image_bytes: bytes, db_url: str):
    """Spawns OCR pipeline in a thread so the HTTP response returns immediately."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(db_url)
    Sess = sessionmaker(bind=engine)
    db   = Sess()
    try:
        bill = db.query(Bill).filter(Bill.id == bill_id).first()
        if bill:
            run_bill_pipeline(db, bill, image_bytes)
    finally:
        db.close()


def _log_to_audit(db: Session, bill: Bill, action: str, decided_by: str, confidence: float = 1.0):
    db.add(AuditLog(
        firm_id          = bill.firm_id,
        client_company_id= bill.client_company_id,
        input_ref        = f"bill:{bill.id}",
        output_ref       = f"voucher:{bill.idempotency_key or 'none'}",
        confidence_score = confidence,
        model_version    = (bill.ocr_result or {}).get("model_version", "unknown"),
        human_decision   = action,
        decided_by       = decided_by,
    ))
    db.commit()


# ──────────────────────────────────────────────────────────────────────────────
# FR-1  Direct Upload
# ──────────────────────────────────────────────────────────────────────────────

@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_bill(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    client_company_id: str = Form(...),
    current_user: User = Depends(require_roles(["partner", "article", "staff", "firm_admin"])),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported file type '{file.content_type}'. Allowed: JPEG, PNG, PDF.")

    image_bytes = await file.read()
    if len(image_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit.")

    bill = Bill(
        firm_id           = current_user.firm_id,
        client_company_id = client_company_id,
        uploaded_by       = current_user.id,
        source            = "direct_upload",
        original_filename = file.filename,
        mime_type         = file.content_type,
        storage_ref       = f"local/bills/{current_user.firm_id}/{file.filename}",
        status            = BillStatus.PENDING_OCR,
    )
    db.add(bill)
    db.commit()
    db.refresh(bill)

    # Kick off async OCR pipeline (non-blocking)
    from app.config import settings
    background_tasks.add_task(_run_pipeline_thread, bill.id, image_bytes, settings.DATABASE_URL)

    return {"bill_id": bill.id, "status": bill.status, "message": "Bill accepted. OCR pipeline started."}


# ──────────────────────────────────────────────────────────────────────────────
# FR-1  WhatsApp Inbound Webhook (stub — wire real provider in later prompt)
# ──────────────────────────────────────────────────────────────────────────────

@router.post("/whatsapp-webhook", status_code=status.HTTP_200_OK)
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Stub WhatsApp inbound webhook.
    Real implementation: validate HMAC, extract media URL, download, enqueue.
    """
    payload = await request.json()
    logger.info(f"[WhatsApp Webhook STUB] Received payload keys: {list(payload.keys())}")
    return {
        "status": "stub",
        "message": "WhatsApp webhook received. Wire real provider (Twilio/WhatsApp Business API) in future prompt.",
        "received_keys": list(payload.keys()),
    }


# ──────────────────────────────────────────────────────────────────────────────
# Status polling  (NFR-Perf-1 — sub-30s turnaround)
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/{bill_id}/status")
def get_bill_status(
    bill_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.firm_id == current_user.firm_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")

    return {
        "bill_id":              bill.id,
        "status":               bill.status,
        "low_confidence_fields":bill.low_confidence_fields or [],
        "draft_voucher":        bill.draft_voucher,
        "ocr_fields":           (bill.ocr_result or {}).get("fields", []),
        "human_corrections":    bill.human_corrections or {},
    }


# ──────────────────────────────────────────────────────────────────────────────
# FR-5  Approve  (article / staff / partner)
# ──────────────────────────────────────────────────────────────────────────────

class ApproveRequest(BaseModel):
    human_corrections: Optional[dict] = None   # overridden field values from UI


@router.post("/{bill_id}/approve")
def approve_bill(
    bill_id: str,
    body: ApproveRequest,
    current_user: User = Depends(require_roles(["partner", "article", "staff"])),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.firm_id == current_user.firm_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")

    # ── Idempotency guard — FR-6: double-approve must not create two Tally entries
    if bill.status in (BillStatus.APPROVED, BillStatus.POSTING, BillStatus.POSTED):
        return {
            "bill_id":    bill.id,
            "status":     bill.status,
            "message":    "Bill already approved/posted. Duplicate approval ignored (idempotent).",
            "idempotent": True,
        }

    if bill.status not in (BillStatus.DRAFT_READY, BillStatus.OCR_COMPLETE):
        raise HTTPException(status_code=409, detail=f"Bill is in state '{bill.status}' and cannot be approved.")

    # Persist corrections + approval
    if body.human_corrections:
        bill.human_corrections = body.human_corrections

    bill.approved_by  = current_user.id
    bill.approved_at  = datetime.now(timezone.utc)
    bill.status       = BillStatus.APPROVED
    db.commit()

    # ── Audit log (FR-5)
    avg_conf = _avg_confidence(bill)
    _log_to_audit(db, bill, "approved", current_user.id, avg_conf)

    # ── FR-6: Hand off to connector (stub — real connector IPC in Prompt 3/5)
    _enqueue_tally_post(bill)

    return {
        "bill_id":  bill.id,
        "status":   bill.status,
        "message":  "Bill approved. Voucher handoff to Tally Connector enqueued.",
        "idempotency_key": bill.idempotency_key,
    }


# ──────────────────────────────────────────────────────────────────────────────
# FR-5  Reject
# ──────────────────────────────────────────────────────────────────────────────

class RejectRequest(BaseModel):
    reason: str


@router.post("/{bill_id}/reject")
def reject_bill(
    bill_id: str,
    body: RejectRequest,
    current_user: User = Depends(require_roles(["partner", "article", "staff"])),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.firm_id == current_user.firm_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")

    if bill.status == BillStatus.POSTED:
        raise HTTPException(status_code=409, detail="Cannot reject a voucher that has already been posted to Tally.")

    bill.status           = BillStatus.REJECTED
    bill.rejection_reason = body.reason
    db.commit()

    avg_conf = _avg_confidence(bill)
    _log_to_audit(db, bill, "rejected", current_user.id, avg_conf)

    return {"bill_id": bill.id, "status": bill.status, "reason": body.reason}


# ──────────────────────────────────────────────────────────────────────────────
# Internals
# ──────────────────────────────────────────────────────────────────────────────

def _avg_confidence(bill: Bill) -> float:
    fields = (bill.ocr_result or {}).get("fields", [])
    if not fields:
        return 0.0
    return sum(f.get("confidence", 0) for f in fields) / len(fields)


def _enqueue_tally_post(bill: Bill):
    """
    Stub handoff to Desktop Connector's OfflineSyncQueue.
    Full IPC wired in Prompt 5/6. Uses the idempotency_key to ensure
    repeated calls cannot create duplicate Tally vouchers.
    """
    if not bill.draft_voucher or not bill.idempotency_key:
        return
    logger.info(
        f"[TallyHandoff STUB] Enqueuing bill {bill.id} "
        f"(idempotency_key={bill.idempotency_key}) for Tally posting."
    )
