import re
import math
import logging
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from difflib import SequenceMatcher

from app.gst_models import (
    Gstr2bEntry, PurchaseRegisterEntry, GstReconciliationMatch,
    ReconMatchStatus, FollowupStatus
)

logger = logging.getLogger(__name__)

# Default reconciliation parameters
DEFAULT_AMOUNT_TOLERANCE = 1.0     # ± ₹1.00 rounding tolerance
DEFAULT_DATE_TOLERANCE_DAYS = 3    # ± 3 days tolerance

def normalize_inv_number(inv: str) -> str:
    """Strips special characters, spaces, and leading zeros for fuzzy invoice matching."""
    if not inv:
        return ""
    cleaned = re.sub(r'[^A-Za-z0-9]', '', str(inv)).upper()
    return cleaned.lstrip('0')

def string_similarity(s1: str, s2: str) -> float:
    """Returns ratio between 0.0 and 1.0."""
    if not s1 or not s2:
        return 0.0
    return SequenceMatcher(None, s1.upper(), s2.upper()).ratio()

def days_difference(date_str1: str, date_str2: str) -> float:
    """Calculates absolute days difference between YYYY-MM-DD strings."""
    try:
        d1 = datetime.strptime(date_str1[:10], "%Y-%m-%d")
        d2 = datetime.strptime(date_str2[:10], "%Y-%m-%d")
        return abs((d1 - d2).days)
    except Exception:
        return 999.0

def compute_match_score(
    gstr: Gstr2bEntry,
    pur: PurchaseRegisterEntry,
    amount_tolerance: float = DEFAULT_AMOUNT_TOLERANCE,
    date_tolerance_days: int = DEFAULT_DATE_TOLERANCE_DAYS
) -> Tuple[float, ReconMatchStatus, Dict[str, Any]]:
    """
    Computes fuzzy matching score between a GSTR-2B entry and a Purchase Register entry.
    """
    discrepancies = {}
    
    # 1. GSTIN Match
    gstin1 = (gstr.gstin or "").upper().strip()
    gstin2 = (pur.supplier_gstin or "").upper().strip()
    gstin_score = 1.0 if gstin1 == gstin2 else string_similarity(gstin1, gstin2)
    if gstin_score < 1.0:
        discrepancies["gstin"] = f"GSTR-2B: {gstin1} vs Purchase: {gstin2}"

    # 2. Invoice Number Match (normalized)
    inv1_norm = normalize_inv_number(gstr.invoice_number)
    inv2_norm = normalize_inv_number(pur.voucher_number)
    inv_score = 1.0 if inv1_norm == inv2_norm else string_similarity(inv1_norm, inv2_norm)
    if inv_score < 1.0:
        discrepancies["invoice_number"] = f"GSTR-2B: {gstr.invoice_number} vs Purchase: {pur.voucher_number}"

    # 3. Amount Match (with tolerance)
    amt_diff = abs(gstr.total_amount - pur.total_amount)
    if amt_diff <= amount_tolerance:
        amt_score = 1.0
    else:
        # Penalize proportional to difference
        amt_score = max(0.0, 1.0 - (amt_diff / max(gstr.total_amount, 1.0)))
        discrepancies["total_amount"] = f"GSTR-2B: ₹{gstr.total_amount:,.2f} vs Purchase: ₹{pur.total_amount:,.2f} (Diff: ₹{amt_diff:,.2f})"

    # 4. Date Match (with tolerance)
    diff_days = days_difference(gstr.invoice_date, pur.voucher_date)
    if diff_days <= date_tolerance_days:
        date_score = 1.0
    else:
        date_score = max(0.0, 1.0 - ((diff_days - date_tolerance_days) / 30.0))
        discrepancies["invoice_date"] = f"GSTR-2B: {gstr.invoice_date} vs Purchase: {pur.voucher_date} ({diff_days} days diff)"

    # Weighted Overall Score
    overall_score = (0.30 * gstin_score) + (0.30 * inv_score) + (0.30 * amt_score) + (0.10 * date_score)

    # Classification
    if overall_score >= 0.88 and amt_diff <= amount_tolerance:
        status = ReconMatchStatus.MATCHED
    elif overall_score >= 0.55:
        status = ReconMatchStatus.PARTIALLY_MATCHED
    else:
        status = ReconMatchStatus.MISMATCHED

    return overall_score, status, discrepancies


def generate_vendor_followup_draft(
    supplier_name: str,
    gstin: str,
    invoice_number: str,
    invoice_date: str,
    amount_gstr2b: float,
    amount_tally: float,
    discrepancy_reason: str
) -> Dict[str, str]:
    """
    FR-9: Generates a vendor follow-up draft (Email + WhatsApp).
    Never auto-sent — requires explicit user review and trigger.
    """
    email_body = (
        f"Dear {supplier_name},\n\n"
        f"We noticed a discrepancy in GST Reconciliation for Invoice No: {invoice_number} dated {invoice_date}.\n"
        f"Details:\n"
        f" - Vendor GSTIN: {gstin}\n"
        f" - Amount in GSTR-2B: ₹{amount_gstr2b:,.2f}\n"
        f" - Amount in Purchase Books: ₹{amount_tally:,.2f}\n"
        f" - Discrepancy Note: {discrepancy_reason}\n\n"
        f"Kindly review and confirm or upload the corrected invoice in your GSTR-1.\n\n"
        f"Regards,\nAccounts Team"
    )

    whatsapp_text = (
        f"Hello {supplier_name}, GST mismatch detected for Inv #{invoice_number} ({invoice_date}). "
        f"GSTR-2B: ₹{amount_gstr2b:,.2f} vs Books: ₹{amount_tally:,.2f}. "
        f"Please check and rectify in GSTR-1."
    )

    return {
        "email_subject": f"GST Reconciliation Discrepancy - Invoice #{invoice_number}",
        "email_body": email_body,
        "whatsapp_text": whatsapp_text,
        "recipient": supplier_name,
        "gstin": gstin
    }


def reconcile_batch(
    gstr2b_items: List[Gstr2bEntry],
    purchase_items: List[PurchaseRegisterEntry],
    amount_tolerance: float = DEFAULT_AMOUNT_TOLERANCE,
    date_tolerance_days: int = DEFAULT_DATE_TOLERANCE_DAYS
) -> List[Dict[str, Any]]:
    """
    FR-8 & NFR-Perf-2: Performs batch reconciliation between GSTR-2B and Purchase Register.
    Designed for fast processing of 10,000+ lines via index maps and greedy best-first matching.
    """
    # Build fast lookup map by normalized invoice number & GSTIN
    pur_map: Dict[str, List[PurchaseRegisterEntry]] = {}
    for p in purchase_items:
        key = normalize_inv_number(p.voucher_number)
        pur_map.setdefault(key, []).append(p)

    results = []
    matched_pur_ids = set()

    for gstr in gstr2b_items:
        best_match = None
        best_score = -1.0
        best_status = ReconMatchStatus.MISMATCHED
        best_discrepancies = {}

        norm_inv = normalize_inv_number(gstr.invoice_number)
        candidate_purchases = pur_map.get(norm_inv, purchase_items)  # fallback to scan all if direct key miss

        for pur in candidate_purchases:
            if pur.id in matched_pur_ids:
                continue
            score, status, disc = compute_match_score(gstr, pur, amount_tolerance, date_tolerance_days)
            if score > best_score:
                best_score = score
                best_match = pur
                best_status = status
                best_discrepancies = disc

        if best_match and best_score >= 0.50:
            matched_pur_ids.add(best_match.id)
            followup_draft = None
            followup_status = FollowupStatus.NOT_NEEDED

            if best_status in (ReconMatchStatus.MISMATCHED, ReconMatchStatus.PARTIALLY_MATCHED):
                disc_str = "; ".join([f"{k}: {v}" for k, v in best_discrepancies.items()])
                followup_draft = generate_vendor_followup_draft(
                    supplier_name=gstr.supplier_name,
                    gstin=gstr.gstin,
                    invoice_number=gstr.invoice_number,
                    invoice_date=gstr.invoice_date,
                    amount_gstr2b=gstr.total_amount,
                    amount_tally=best_match.total_amount,
                    discrepancy_reason=disc_str
                )
                followup_status = FollowupStatus.PENDING

            results.append({
                "firm_id": gstr.firm_id,
                "client_company_id": gstr.client_company_id,
                "gstr2b_entry_id": gstr.id,
                "purchase_entry_id": best_match.id,
                "status": best_status,
                "match_score": round(best_score, 4),
                "discrepancy_details": best_discrepancies,
                "followup_status": followup_status,
                "followup_draft": followup_draft
            })
        else:
            # Unmatched GSTR-2B item
            disc_str = "Invoice present in GSTR-2B but missing in Tally Purchase Register"
            followup_draft = generate_vendor_followup_draft(
                supplier_name=gstr.supplier_name,
                gstin=gstr.gstin,
                invoice_number=gstr.invoice_number,
                invoice_date=gstr.invoice_date,
                amount_gstr2b=gstr.total_amount,
                amount_tally=0.0,
                discrepancy_reason=disc_str
            )
            results.append({
                "firm_id": gstr.firm_id,
                "client_company_id": gstr.client_company_id,
                "gstr2b_entry_id": gstr.id,
                "purchase_entry_id": None,
                "status": ReconMatchStatus.MISMATCHED,
                "match_score": 0.0,
                "discrepancy_details": {"missing": disc_str},
                "followup_status": FollowupStatus.PENDING,
                "followup_draft": followup_draft
            })

    return results
