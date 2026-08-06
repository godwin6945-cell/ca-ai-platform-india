"""
Bill Processing Pipeline — FR-2, FR-3, FR-4.
Async background task: image → PII mask → OCR → confidence flag → draft voucher.

Issue #1 fix: confidence threshold now read from firm_settings table, not a constant.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from sqlalchemy.orm import Session

from app.bill_models import Bill, BillStatus, VoucherType
from app.vision.extractor import VisionExtractor, ExtractionResult, StubVisionExtractor
from app.pii_masker import pii_masker
from app.models import AuditLog

logger = logging.getLogger(__name__)

# System-wide fallback — only used when firm_settings row is absent.
# Authoritative value lives in the firm_settings.confidence_threshold DB column.
SYSTEM_DEFAULT_CONFIDENCE_THRESHOLD = 0.85
# Re-export so existing test imports keep working
DEFAULT_CONFIDENCE_THRESHOLD = SYSTEM_DEFAULT_CONFIDENCE_THRESHOLD


def _get_firm_threshold(db: Session, firm_id: str, override: Optional[float]) -> float:
    """
    Resolve confidence threshold in priority order:
      1. caller-supplied override (tests / admin API)
      2. firm_settings.confidence_threshold
      3. SYSTEM_DEFAULT_CONFIDENCE_THRESHOLD
    """
    if override is not None:
        return override
    try:
        from app.firm_settings import get_or_create_firm_settings
        settings = get_or_create_firm_settings(db, firm_id)
        return settings.confidence_threshold
    except Exception:
        return SYSTEM_DEFAULT_CONFIDENCE_THRESHOLD


def _derive_voucher_type(fields_dict: Dict[str, Any]) -> VoucherType:
    """Simple heuristic: IGST implies interstate purchase; zero IGST → purchase (local)."""
    igst_raw = fields_dict.get("igst", {}).get("value", "₹0.00")
    if isinstance(igst_raw, str):
        igst_val = float(igst_raw.replace("₹", "").replace(",", "").strip() or 0)
    else:
        igst_val = float(igst_raw or 0)
    return VoucherType.PURCHASE   # extend to PAYMENT/JOURNAL based on doc type later


def _build_draft_voucher(
    bill: Bill,
    fields_dict: Dict[str, Any],
    voucher_type: VoucherType,
    idempotency_key: str,
) -> Dict[str, Any]:
    vendor = fields_dict.get("vendor_name", {}).get("value", "Unknown Vendor")
    total  = fields_dict.get("total_amount", {}).get("value", "0")
    date   = fields_dict.get("invoice_date", {}).get("value", "")
    inv_no = fields_dict.get("invoice_number", {}).get("value", "")

    return {
        "idempotency_key":  idempotency_key,
        "voucher_type":     voucher_type.value,
        "date":             date,
        "narration":        f"Purchase from {vendor} — Invoice {inv_no} (AI draft, pending CA approval)",
        "ledger_entries": [
            {"ledger_name": "Purchase Account", "amount": total, "is_debit": True},
            {"ledger_name": vendor,              "amount": total, "is_debit": False},
        ],
        "source_bill_id":   bill.id,
        "generated_at":     datetime.now(timezone.utc).isoformat(),
    }


def run_bill_pipeline(
    db: Session,
    bill: Bill,
    image_bytes: bytes,
    extractor: Optional[VisionExtractor] = None,
    confidence_threshold: Optional[float] = None,   # None → read from firm_settings
) -> Bill:
    """
    FR-2, FR-3, FR-4: Full OCR extraction + confidence flagging + draft voucher generation.
    Runs synchronously within a background task worker.
    """
    extractor = extractor or StubVisionExtractor()
    threshold = _get_firm_threshold(db, bill.firm_id, confidence_threshold)

    try:
        # ── PII MASKING (DPDP / CONTRIBUTING.md requirement) ─────────────────
        masked_bytes = pii_masker.mask_image_bytes(image_bytes)

        # ── OCR EXTRACTION ────────────────────────────────────────────────────
        result: ExtractionResult = extractor.extract(masked_bytes, bill.mime_type or "image/jpeg")
        ocr_dict = result.to_dict()

        # ── CONFIDENCE SCORING ────────────────────────────────────────────────
        fields_dict: Dict[str, Any] = {}
        low_conf_keys: List[str] = []
        for f in result.fields:
            fields_dict[f.key] = {"value": f.value, "confidence": f.confidence}
            if f.confidence < threshold:
                low_conf_keys.append(f.key)

        # ── DRAFT VOUCHER (FR-4, never auto-posted) ───────────────────────────
        idempotency_key = str(uuid.uuid4())
        voucher_type    = _derive_voucher_type(fields_dict)
        draft_voucher   = _build_draft_voucher(bill, fields_dict, voucher_type, idempotency_key)

        # ── PERSIST ───────────────────────────────────────────────────────────
        bill.ocr_result            = ocr_dict
        bill.confidence_threshold  = threshold      # snapshot the used threshold
        bill.low_confidence_fields = low_conf_keys
        bill.draft_voucher         = draft_voucher
        bill.voucher_type          = voucher_type
        bill.idempotency_key       = idempotency_key
        bill.status                = BillStatus.DRAFT_READY
        db.commit()
        db.refresh(bill)
        logger.info(
            f"[Pipeline] Bill {bill.id} → DRAFT_READY "
            f"(threshold={threshold:.0%}, {len(low_conf_keys)} low-conf fields)"
        )

    except Exception as e:
        bill.status = BillStatus.OCR_FAILED
        db.commit()
        logger.error(f"[Pipeline] Bill {bill.id} OCR FAILED: {e}")

    return bill
