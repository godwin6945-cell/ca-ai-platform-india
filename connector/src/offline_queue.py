import sqlite3
import os
import json
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

OFFLINE_DB_PATH = os.path.join(os.path.expanduser("~"), ".tally_connector_offline.db")

class OfflineSyncQueue:
    """
    FR-10, FR-27, Section 5.3: Offline & Degraded Mode Queue.
    Queues outgoing changes locally when cloud connection is lost.
    Enforces client-generated idempotency keys to prevent duplicate voucher creation on sync reconnect.
    Includes conflict resolution: Tally wins if directly edited in Tally after queue creation.
    """
    def __init__(self, db_path: str = OFFLINE_DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pending_vouchers (
                    idempotency_key TEXT PRIMARY KEY,
                    firm_id TEXT NOT NULL,
                    client_company_id TEXT NOT NULL,
                    company_name TEXT NOT NULL,
                    voucher_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'PENDING',
                    conflict_reason TEXT
                )
            """)
            conn.commit()

    def enqueue_voucher(
        self,
        idempotency_key: str,
        firm_id: str,
        client_company_id: str,
        company_name: str,
        voucher_type: str,
        payload: Dict[str, Any]
    ) -> bool:
        """Enqueues voucher locally with idempotency key. Ignores duplicates."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR IGNORE INTO pending_vouchers 
                    (idempotency_key, firm_id, client_company_id, company_name, voucher_type, payload_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (idempotency_key, firm_id, client_company_id, company_name, voucher_type, json.dumps(payload)))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to enqueue voucher: {e}")
            return False

    def get_pending_vouchers(self) -> List[Dict[str, Any]]:
        """Fetches all pending items awaiting cloud/Tally sync."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT idempotency_key, firm_id, client_company_id, company_name, voucher_type, payload_json, created_at FROM pending_vouchers WHERE status = 'PENDING'")
            rows = cursor.fetchall()
            items = []
            for row in rows:
                items.append({
                    "idempotency_key": row[0],
                    "firm_id": row[1],
                    "client_company_id": row[2],
                    "company_name": row[3],
                    "voucher_type": row[4],
                    "payload": json.loads(row[5]),
                    "created_at": row[6]
                })
            return items

    def mark_completed(self, idempotency_key: str):
        """Marks sync item completed after successful idempotent execution."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM pending_vouchers WHERE idempotency_key = ?", (idempotency_key,))
            conn.commit()

    def mark_superseded(self, idempotency_key: str, reason: str = "Tally direct edit supersedes queued change"):
        """
        Issue #5 Voucher Sync Conflict Rule:
        Tally wins if directly edited in Tally after queued change was created.
        Flags the queued change as 'SUPERSEDED_NEEDS_REVIEW' instead of auto-overwriting.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE pending_vouchers SET status = 'SUPERSEDED_NEEDS_REVIEW', conflict_reason = ? WHERE idempotency_key = ?",
                (reason, idempotency_key)
            )
            conn.commit()
            logger.warning(f"Voucher {idempotency_key} marked SUPERSEDED_NEEDS_REVIEW: {reason}")
