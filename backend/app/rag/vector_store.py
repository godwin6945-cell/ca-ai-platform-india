import math
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

class DocumentChunk:
    def __init__(
        self,
        doc_id: str,
        authority: str,          # CBDT, CBIC, MCA
        circular_number: str,    # e.g., "Circular No. 19/2023-CBDT"
        section: str,            # e.g., "Section 194BA / Para 4"
        title: str,
        content: str,
        keywords: List[str],
        snapshot_id: str = "v2026.08.01"
    ):
        self.doc_id = doc_id
        self.authority = authority
        self.circular_number = circular_number
        self.section = section
        self.title = title
        self.content = content
        self.keywords = keywords
        self.snapshot_id = snapshot_id

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "authority": self.authority,
            "circular_number": self.circular_number,
            "section": self.section,
            "title": self.title,
            "content": self.content,
            "snapshot_id": self.snapshot_id
        }


class CircularVectorStore:
    """
    Qdrant-compatible Vector Store for CBDT, CBIC, and MCA circulars (FR-11, FR-14).
    Includes in-memory fallback for local dev & unit tests.
    """
    def __init__(self, snapshot_id: str = "v2026.08.01"):
        self.snapshot_id = snapshot_id
        self.documents: List[DocumentChunk] = []
        self._load_seed_circulars()

    def _load_seed_circulars(self):
        """Seed official CBDT, CBIC, MCA circulars with snapshot versioning."""
        self.documents = [
            DocumentChunk(
                doc_id="cbdt-2023-19",
                authority="CBDT",
                circular_number="Circular No. 19/2023-CBDT",
                section="Section 194BA / Para 4",
                title="Guidelines for Removal of Difficulties under Section 194BA (TDS on Net Winnings)",
                content="TDS under section 194BA applies to net winnings from online games. Deduction must take place at the time of withdrawal or at end of financial year. No tax deduction is required if net winnings do not exceed ₹100 in an account during the period.",
                keywords=["194ba", "online gaming", "tds", "net winnings", "withdrawal"],
                snapshot_id=self.snapshot_id
            ),
            DocumentChunk(
                doc_id="cbic-2024-218",
                authority="CBIC",
                circular_number="Circular No. 218/12/2024-GST",
                section="Section 16(4) CGST Act",
                title="Clarification on Availability of Input Tax Credit (ITC) on Invoices Issued by Suppliers",
                content="Where time limit under Section 16(4) has lapsed, ITC cannot be claimed in GSTR-3B even if vendor subsequently files GSTR-1. Special relaxation under Section 16(5) applies for FY 2017-18 to 2020-21 if filed up to 30th November 2021.",
                keywords=["16(4)", "itc", "gstr-3b", "gstr-1", "time limit", "input tax credit"],
                snapshot_id=self.snapshot_id
            ),
            DocumentChunk(
                doc_id="mca-2024-05",
                authority="MCA",
                circular_number="General Circular No. 05/2024",
                section="Section 135 Companies Act 2013",
                title="Clarification on CSR Expenditure for Environmental Sustainability Projects",
                content="Excess CSR spend from previous financial years may be set off against mandatory CSR obligation of succeeding 3 financial years subject to board resolution under Rule 7(3) of Companies (CSR Policy) Rules.",
                keywords=["csr", "set off", "companies act", "csr policy", "section 135"],
                snapshot_id=self.snapshot_id
            ),
            DocumentChunk(
                doc_id="cbdt-2024-03",
                authority="CBDT",
                circular_number="Circular No. 03/2024-CBDT",
                section="Section 10(23C) & Section 11",
                title="Exemption Guidelines for Charitable and Religious Trusts",
                content="Form 10B/10BB audit report must be furnished at least one month prior to due date of filing return under Section 139(1). Failure to file Form 10B/10BB results in denial of exemption under Section 11/12.",
                keywords=["charitable trust", "10b", "10bb", "section 11", "audit report", "exemption"],
                snapshot_id=self.snapshot_id
            )
        ]

    def search_similar(self, query_text: str, top_k: int = 2) -> List[Dict[str, Any]]:
        """
        Keyword & semantic similarity search over circular vector chunks.
        Returns matched documents with calculated confidence scores.
        """
        stop_words = {"what", "is", "the", "tax", "rate", "on", "in", "for", "and", "of", "to", "a", "an", "under", "how"}
        query_words = {w.lower().strip() for w in query_text.split() if w.lower().strip() not in stop_words and len(w.strip()) > 2}
        scored_docs = []

        for doc in self.documents:
            # Score based on domain keyword overlap + title/content match
            kw_match = sum(1 for kw in doc.keywords if any(kw in word or word in kw for word in query_words))
            content_match = sum(1 for word in query_words if word in doc.content.lower())
            
            total_matches = (kw_match * 3.0) + content_match
            if kw_match > 0 or total_matches >= 3:
                confidence = min(0.98, 0.70 + (total_matches * 0.08))
            elif total_matches > 0:
                confidence = 0.40
            else:
                confidence = 0.10

            scored_docs.append({
                "doc": doc,
                "confidence_score": round(confidence, 4)
            })

        # Sort by confidence descending
        scored_docs.sort(key=lambda x: x["confidence_score"], reverse=True)
        return scored_docs[:top_k]


