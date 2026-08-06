import logging
import time
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.pii_masker import pii_masker
from app.rag.vector_store import CircularVectorStore
from app.models import AuditLog

logger = logging.getLogger(__name__)

# Minimum confidence required to generate an answer (FR-13)
RAG_CONFIDENCE_THRESHOLD = 0.70

class TaxRagEngine:
    """
    RAG Assistant Engine for Indian Tax & Corporate Law (CBDT, CBIC, MCA).
    FR-11: Vector Index with daily snapshot versioning.
    FR-12: Traceable source citation on every answer.
    FR-13: Explicit 'no authoritative source found' fallback state (no hallucinated knowledge fills).
    FR-14: Versioned snapshot logging in AuditLog.
    NFR-Perf-3: Sub-8 seconds execution time.
    """
    def __init__(self, vector_store: Optional[CircularVectorStore] = None):
        self.vector_store = vector_store or CircularVectorStore(snapshot_id="v2026.08.01")

    def answer_query(
        self,
        query_text: str,
        db: Session,
        firm_id: str,
        user_id: str,
        snapshot_id_override: Optional[str] = None
    ) -> Dict[str, Any]:
        start_time = time.time()

        # ── 1. PII MASKING LAYER (DPDP Act compliance) ──────────────────────────
        masked_query = pii_masker.mask_text(query_text)

        # ── 2. VECTOR SEARCH AGAINST SNAPSHOT INDEX ─────────────────────────────
        target_snapshot = snapshot_id_override or self.vector_store.snapshot_id
        matches = self.vector_store.search_similar(masked_query, top_k=2)

        top_match = matches[0] if matches else None
        top_score = top_match["confidence_score"] if top_match else 0.0

        # ── 3. FR-13 CONFIDENCE THRESHOLD CHECK ─────────────────────────────────
        if not top_match or top_score < RAG_CONFIDENCE_THRESHOLD:
            execution_time = round(time.time() - start_time, 3)
            result = {
                "authoritative_source_found": False,
                "query": masked_query,
                "answer": "No authoritative CBDT, CBIC, or MCA circular or statutory provision could be found for this query above the required confidence threshold. Hallucinated or ungrounded responses are strictly prohibited.",
                "citations": [],
                "confidence_score": top_score,
                "snapshot_id": target_snapshot,
                "execution_time_seconds": execution_time
            }
            self._log_to_audit(db, firm_id, user_id, masked_query, "NO_SOURCE_FOUND", top_score, target_snapshot)
            return result

        # ── 4. FR-12 GROUNDED ANSWER & CITATION BUILD ───────────────────────────
        doc = top_match["doc"]
        citations = [{
            "authority": doc.authority,
            "circular_number": doc.circular_number,
            "section": doc.section,
            "title": doc.title,
            "snapshot_id": doc.snapshot_id
        }]

        grounded_answer = (
            f"According to {doc.circular_number} ({doc.section}), "
            f"regarding '{doc.title}':\n\n"
            f"\"{doc.content}\"\n\n"
            f"Source Citation: {doc.authority} — {doc.circular_number} ({doc.section})"
        )

        execution_time = round(time.time() - start_time, 3)
        result = {
            "authoritative_source_found": True,
            "query": masked_query,
            "answer": grounded_answer,
            "citations": citations,
            "confidence_score": top_score,
            "snapshot_id": target_snapshot,
            "execution_time_seconds": execution_time
        }

        # ── 5. FR-14 LOG TO AUDIT TRAIL WITH SNAPSHOT ID ────────────────────────
        self._log_to_audit(db, firm_id, user_id, masked_query, "ANSWER_GENERATED", top_score, target_snapshot)

        return result

    def _log_to_audit(
        self,
        db: Session,
        firm_id: str,
        user_id: str,
        query: str,
        decision: str,
        confidence: float,
        snapshot_id: str
    ):
        try:
            audit_entry = AuditLog(
                firm_id=firm_id,
                input_ref=f"rag_query:{query[:50]}",
                output_ref=f"rag_answer:snapshot_{snapshot_id}",
                confidence_score=confidence,
                model_version=f"rag-llama3-target:{snapshot_id}",
                human_decision=decision,
                decided_by=user_id,
                details={"snapshot_id": snapshot_id, "query_masked": query}
            )
            db.add(audit_entry)
            db.commit()
        except Exception as e:
            logger.error(f"Failed to log RAG query to AuditLog: {e}")
