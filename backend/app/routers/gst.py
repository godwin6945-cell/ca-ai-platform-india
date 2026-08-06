from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.dependencies import get_current_user, require_roles
from app.gst_models import (
    Gstr2bEntry, PurchaseRegisterEntry, GstReconciliationMatch,
    ReconMatchStatus, FollowupStatus
)
from app.gst.provider import MockGSTDataProvider
from app.gst.reconciler import reconcile_batch, generate_vendor_followup_draft

router = APIRouter(prefix="/api/gst", tags=["GST Reconciliation – Module B"])

class Pull2bRequest(BaseModel):
    client_company_id: str
    gstin: str
    return_period: str = "072026"

class ReconcileRequest(BaseModel):
    client_company_id: str
    amount_tolerance: float = 1.0
    date_tolerance_days: int = 3

class BulkFollowupRequest(BaseModel):
    match_ids: List[str]

# ──────────────────────────────────────────────────────────────────────────────
# FR-7: Pull GSTR-2B Data
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/pull-2b", status_code=status.HTTP_200_OK)
def pull_gstr2b(
    payload: Pull2bRequest,
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin"])),
    db: Session = Depends(get_db)
):
    provider = MockGSTDataProvider()
    items = provider.fetch_gstr2b(payload.gstin, payload.return_period)

    # Save to database
    saved_entries = []
    for item in items:
        entry = Gstr2bEntry(
            firm_id=current_user.firm_id,
            client_company_id=payload.client_company_id,
            gstin=item.gstin,
            supplier_name=item.supplier_name,
            invoice_number=item.invoice_number,
            invoice_date=item.invoice_date,
            taxable_value=item.taxable_value,
            cgst=item.cgst,
            sgst=item.sgst,
            igst=item.igst,
            total_amount=item.total_amount,
            filing_period=item.filing_period
        )
        db.add(entry)
        saved_entries.append(entry)

    db.commit()
    return {
        "status": "success",
        "pulled_count": len(saved_entries),
        "message": f"Successfully pulled {len(saved_entries)} GSTR-2B records for {payload.return_period}."
    }

# ──────────────────────────────────────────────────────────────────────────────
# FR-8 & FR-10: Trigger Reconciliation Batch Worker
# ──────────────────────────────────────────────────────────────────────────────
def _run_reconcile_job(firm_id: str, client_company_id: str, amount_tolerance: float, date_tolerance_days: int, db_url: str):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    engine = create_engine(db_url)
    SessionClass = sessionmaker(bind=engine)
    db = SessionClass()

    try:
        gstr_entries = db.query(Gstr2bEntry).filter(
            Gstr2bEntry.firm_id == firm_id,
            Gstr2bEntry.client_company_id == client_company_id
        ).all()

        pur_entries = db.query(PurchaseRegisterEntry).filter(
            PurchaseRegisterEntry.firm_id == firm_id,
            PurchaseRegisterEntry.client_company_id == client_company_id
        ).all()

        results = reconcile_batch(
            gstr2b_items=gstr_entries,
            purchase_items=pur_entries,
            amount_tolerance=amount_tolerance,
            date_tolerance_days=date_tolerance_days
        )

        # Clear previous run results for this company
        db.query(GstReconciliationMatch).filter(
            GstReconciliationMatch.firm_id == firm_id,
            GstReconciliationMatch.client_company_id == client_company_id
        ).delete()

        # Insert new matches
        for r in results:
            match_row = GstReconciliationMatch(
                firm_id=r["firm_id"],
                client_company_id=r["client_company_id"],
                gstr2b_entry_id=r["gstr2b_entry_id"],
                purchase_entry_id=r["purchase_entry_id"],
                status=r["status"],
                match_score=r["match_score"],
                discrepancy_details=r["discrepancy_details"],
                followup_status=r["followup_status"],
                followup_draft=r["followup_draft"]
            )
            db.add(match_row)
        db.commit()
    finally:
        db.close()

@router.post("/reconcile", status_code=status.HTTP_202_ACCEPTED)
def trigger_reconciliation(
    payload: ReconcileRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles(["partner", "staff", "firm_admin"])),
    db: Session = Depends(get_db)
):
    from app.config import settings
    background_tasks.add_task(
        _run_reconcile_job,
        current_user.firm_id,
        payload.client_company_id,
        payload.amount_tolerance,
        payload.date_tolerance_days,
        settings.DATABASE_URL
    )
    return {
        "status": "processing",
        "message": "Reconciliation job started in background (NFR-Perf-2 batch worker)."
    }

# ──────────────────────────────────────────────────────────────────────────────
# FR-8: Get Mismatch & Reconciliation Grid Data
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/mismatches")
def get_mismatches(
    client_company_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(GstReconciliationMatch).filter(
        GstReconciliationMatch.firm_id == current_user.firm_id
    )

    if client_company_id:
        query = query.filter(GstReconciliationMatch.client_company_id == client_company_id)
    if status_filter:
        query = query.filter(GstReconciliationMatch.status == status_filter)

    matches = query.all()
    
    # Return formatted rows for TanStack Table frontend grid
    rows = []
    for m in matches:
        gstr = db.query(Gstr2bEntry).filter(Gstr2bEntry.id == m.gstr2b_entry_id).first() if m.gstr2b_entry_id else None
        pur = db.query(PurchaseRegisterEntry).filter(PurchaseRegisterEntry.id == m.purchase_entry_id).first() if m.purchase_entry_id else None

        rows.append({
            "id": m.id,
            "status": m.status.value if hasattr(m.status, 'value') else m.status,
            "match_score": m.match_score,
            "discrepancy_details": m.discrepancy_details or {},
            "followup_status": m.followup_status.value if hasattr(m.followup_status, 'value') else m.followup_status,
            "followup_draft": m.followup_draft,
            "gstr2b": {
                "supplier_name": gstr.supplier_name if gstr else "—",
                "gstin": gstr.gstin if gstr else "—",
                "invoice_number": gstr.invoice_number if gstr else "—",
                "invoice_date": gstr.invoice_date if gstr else "—",
                "total_amount": gstr.total_amount if gstr else 0.0,
            } if gstr else None,
            "purchase": {
                "supplier_name": pur.supplier_name if pur else "—",
                "gstin": pur.supplier_gstin if pur else "—",
                "voucher_number": pur.voucher_number if pur else "—",
                "voucher_date": pur.voucher_date if pur else "—",
                "total_amount": pur.total_amount if pur else 0.0,
            } if pur else None
        })

    return {"matches": rows, "total_count": len(rows)}

# ──────────────────────────────────────────────────────────────────────────────
# FR-9: Bulk Vendor Follow-up Draft Generation
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/generate-followups")
def bulk_generate_followups(
    payload: BulkFollowupRequest,
    current_user: User = Depends(require_roles(["partner", "staff"])),
    db: Session = Depends(get_db)
):
    matches = db.query(GstReconciliationMatch).filter(
        GstReconciliationMatch.id.in_(payload.match_ids),
        GstReconciliationMatch.firm_id == current_user.firm_id
    ).all()

    from app.firm_settings import get_or_create_firm_settings
    firm_st = get_or_create_firm_settings(db, current_user.firm_id)
    threshold = firm_st.confidence_threshold

    drafts = []
    blocked_low_confidence = []

    for m in matches:
        # NFR-Security-1: Matches below confidence threshold CANNOT be bulk auto-processed.
        # Must be individually reviewed by human.
        if m.match_score is not None and m.match_score < threshold:
            blocked_low_confidence.append({
                "match_id": m.id,
                "score": m.match_score,
                "reason": f"Match score {m.match_score:.2f} is below firm threshold {threshold:.2f}. Manual review required."
            })
            continue

        if m.followup_draft:
            m.followup_status = FollowupStatus.DRAFTED
            drafts.append({
                "match_id": m.id,
                "draft": m.followup_draft
            })

    db.commit()
    return {
        "status": "success",
        "generated_count": len(drafts),
        "blocked_count": len(blocked_low_confidence),
        "drafts": drafts,
        "blocked_low_confidence": blocked_low_confidence,
        "message": f"Generated {len(drafts)} vendor follow-up draft(s). {len(blocked_low_confidence)} low-confidence match(es) blocked for mandatory manual review."
    }
