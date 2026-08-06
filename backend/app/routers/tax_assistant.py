from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.dependencies import get_current_user
from app.rag.engine import TaxRagEngine

router = APIRouter(prefix="/api/tax-assistant", tags=["Tax RAG Assistant – Module C"])

class TaxQueryRequest(BaseModel):
    query: str
    snapshot_id_override: Optional[str] = None

rag_engine = TaxRagEngine()

@router.post("/query", status_code=status.HTTP_200_OK)
def ask_tax_assistant(
    payload: TaxQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query text cannot be empty.")

    result = rag_engine.answer_query(
        query_text=payload.query,
        db=db,
        firm_id=current_user.firm_id,
        user_id=current_user.id,
        snapshot_id_override=payload.snapshot_id_override
    )
    return result

@router.get("/snapshot-info")
def get_snapshot_info(current_user: User = Depends(get_current_user)):
    return {
        "snapshot_id": rag_engine.vector_store.snapshot_id,
        "indexed_circulars_count": len(rag_engine.vector_store.documents),
        "authorities_covered": ["CBDT", "CBIC", "MCA"],
        "last_refreshed": "2026-08-05T00:00:00Z"
    }
