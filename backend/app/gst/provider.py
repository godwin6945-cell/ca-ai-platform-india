from abc import ABC, abstractmethod
from typing import List, Dict, Any
from datetime import datetime, timezone

class Gstr2bItem:
    def __init__(
        self,
        gstin: str,
        supplier_name: str,
        invoice_number: str,
        invoice_date: str,       # YYYY-MM-DD
        taxable_value: float,
        cgst: float,
        sgst: float,
        igst: float,
        total_amount: float,
        itc_availability: str = "Y",
        filing_period: str = "072026"
    ):
        self.gstin = gstin
        self.supplier_name = supplier_name
        self.invoice_number = invoice_number
        self.invoice_date = invoice_date
        self.taxable_value = taxable_value
        self.cgst = cgst
        self.sgst = sgst
        self.igst = igst
        self.total_amount = total_amount
        self.itc_availability = itc_availability
        self.filing_period = filing_period

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gstin": self.gstin,
            "supplier_name": self.supplier_name,
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date,
            "taxable_value": self.taxable_value,
            "cgst": self.cgst,
            "sgst": self.sgst,
            "igst": self.igst,
            "total_amount": self.total_amount,
            "itc_availability": self.itc_availability,
            "filing_period": self.filing_period
        }


class GSTDataProvider(ABC):
    """
    Pluggable interface for pulling GSTR-2B data via authorized GSTN channels.
    Allows swapping real GSTN GSP API integration without modifying business logic.
    """
    @abstractmethod
    def fetch_gstr2b(self, gstin: str, return_period: str) -> List[Gstr2bItem]:
        """Fetch GSTR-2B line items for a client GSTIN and period (MMYYYY)."""
        pass


class MockGSTDataProvider(GSTDataProvider):
    """
    Mock implementation returning realistic GSTR-2B data for testing and local dev.
    Includes exact matches, near-miss amount differences, typos, and missing items.
    """
    def fetch_gstr2b(self, gstin: str, return_period: str) -> List[Gstr2bItem]:
        return [
            # Exact Match candidate
            Gstr2bItem(
                gstin="29AABCU9603R1ZX",
                supplier_name="Reliance Industries Ltd",
                invoice_number="INV-2026-00423",
                invoice_date="2026-07-15",
                taxable_value=100000.0,
                cgst=9000.0,
                sgst=9000.0,
                igst=0.0,
                total_amount=118000.0
            ),
            # Near-miss Amount (within tolerance e.g., ₹0.75 difference due to rounding)
            Gstr2bItem(
                gstin="27AAACS3840C1Z9",
                supplier_name="Shree Ceramics",
                invoice_number="SC-2026-789",
                invoice_date="2026-07-20",
                taxable_value=40000.0,
                cgst=3600.0,
                sgst=3600.0,
                igst=0.0,
                total_amount=47200.75
            ),
            # GSTIN typo / mismatch candidate
            Gstr2bItem(
                gstin="07AAAAA0000A1Z5",
                supplier_name="Apex Logistics",
                invoice_number="APX-9988",
                invoice_date="2026-07-22",
                taxable_value=15000.0,
                cgst=1350.0,
                sgst=1350.0,
                igst=0.0,
                total_amount=17700.0
            ),
            # Unmatched GSTR-2B item (vendor uploaded, missing in Tally)
            Gstr2bItem(
                gstin="33BBBCC1111B1Z2",
                supplier_name="Southern Steel Corp",
                invoice_number="SSC-4411",
                invoice_date="2026-07-25",
                taxable_value=50000.0,
                cgst=0.0,
                sgst=0.0,
                igst=9000.0,
                total_amount=59000.0
            )
        ]
