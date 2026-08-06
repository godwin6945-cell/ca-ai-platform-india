"""
Pluggable Account Aggregator (AA) Provider Interface — FR-19, FR-20, FR-21.

Architecture:
  • FR-19: Request bank data ONLY through a licensed AA intermediary (Setu, Finvu, Anumati).
    ZERO screen scraping and ZERO storage of client banking credentials.
  • FR-20: Store consent_artifact_id against every batch of bank data ingested.
  • FR-21: Stop pulling data immediately when client consent expires or is revoked,
    logging security event and notifying CA.
"""
import abc
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.bank_models import (
    AAConsentArtifact, AAConsentStatus, BankStatementBatch, BankTransaction
)
from app.pii_masker import pii_masker
from app.database import log_security_event

logger = logging.getLogger(__name__)


class ConsentRevokedException(Exception):
    """Raised when an automated data pull attempt is made on a REVOKED consent artifact (FR-21)."""
    pass


class ConsentExpiredException(Exception):
    """Raised when an automated data pull attempt is made on an EXPIRED consent artifact (FR-21)."""
    pass


class AAProvider(abc.ABC):
    """
    Pluggable Account Aggregator Partner Interface.
    Implementations integrate with AA licensed FIU/FIP gateways (e.g. Setu, Finvu, Anumati).
    """

    @abc.abstractmethod
    def create_consent_request(
        self,
        firm_id: str,
        client_company_id: str,
        data_principal_id: str,
        valid_until: datetime,
        data_types: List[str]
    ) -> Dict[str, Any]:
        """Initiates an AA consent handle request for client approval."""
        pass

    @abc.abstractmethod
    def fetch_consent_status(self, consent_artifact_id: str) -> AAConsentStatus:
        """Polls current AA gateway consent status (ACTIVE, EXPIRED, REVOKED)."""
        pass

    @abc.abstractmethod
    def fetch_and_ingest_bank_data(
        self,
        consent_artifact: AAConsentArtifact,
        period_start: str,
        period_end: str,
        db: Session
    ) -> BankStatementBatch:
        """
        Fetch encrypted bank payload from AA intermediary, decrypt inside boundary,
        and ingest BankStatementBatch with consent_artifact_id traceability.
        """
        pass


class MockAAProvider(AAProvider):
    """
    Pluggable Mock AA Provider simulating Setu / Finvu / Anumati licensed AA Intermediary.
    Strictly enforces FR-21 revocation/expiry halt before fetching any payload.
    """

    def __init__(self, provider_name: str = "Setu AA Intermediary"):
        self.provider_name = provider_name

    def create_consent_request(
        self,
        firm_id: str,
        client_company_id: str,
        data_principal_id: str,
        valid_until: datetime,
        data_types: List[str]
    ) -> Dict[str, Any]:
        import uuid
        artifact_id = f"aa_art_{uuid.uuid4().hex[:12]}"
        return {
            "consent_artifact_id": artifact_id,
            "aa_provider_name": self.provider_name,
            "data_principal_id": data_principal_id,
            "status": AAConsentStatus.ACTIVE.value,
            "requested_data_types": data_types,
            "valid_until": valid_until.isoformat(),
            "consent_handle_url": f"https://aa-sandbox.{self.provider_name.lower().replace(' ', '')}.in/consent/{artifact_id}"
        }

    def fetch_consent_status(self, consent_artifact_id: str) -> AAConsentStatus:
        return AAConsentStatus.ACTIVE

    def fetch_and_ingest_bank_data(
        self,
        consent_artifact: AAConsentArtifact,
        period_start: str,
        period_end: str,
        db: Session
    ) -> BankStatementBatch:
        # ── FR-21: REVOCATION & EXPIRY GUARD ─────────────────────────────────
        now = datetime.now(timezone.utc)

        if consent_artifact.status == AAConsentStatus.REVOKED:
            log_security_event(
                db=db,
                event_type="AA_DATA_PULL_BLOCKED_REVOKED",
                description=f"SECURITY INCIDENT: Data pull attempt HALTED for revoked AA consent artifact '{consent_artifact.consent_artifact_id}'.",
                firm_id=consent_artifact.firm_id
            )
            raise ConsentRevokedException(
                f"FR-21 Violation: Client consent artifact '{consent_artifact.consent_artifact_id}' "
                f"was REVOKED on {consent_artifact.revoked_at}. Data pulls halted immediately."
            )

        valid_until = consent_artifact.valid_until
        if valid_until and valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)

        if consent_artifact.status == AAConsentStatus.EXPIRED or valid_until < now:
            consent_artifact.status = AAConsentStatus.EXPIRED
            db.commit()
            log_security_event(
                db=db,
                event_type="AA_DATA_PULL_BLOCKED_EXPIRED",
                description=f"Data pull attempt HALTED for expired AA consent artifact '{consent_artifact.consent_artifact_id}'.",
                firm_id=consent_artifact.firm_id
            )
            raise ConsentExpiredException(
                f"FR-21 Violation: Client consent artifact '{consent_artifact.consent_artifact_id}' "
                f"EXPIRED on {consent_artifact.valid_until}. Data pulls halted immediately."
            )

        # ── DECRYPTION & INGESTION INSIDE ISOLATED MEMORY BOUNDARY ───────────
        # Simulate encrypted AA FIU payload received from FI (e.g. HDFC Bank)
        raw_account_number = "987654321012345"  # Decrypted in memory, NEVER logged
        masked_account_number = f"A/C *******{raw_account_number[-4:]}"

        # Create BankStatementBatch with FR-20 consent_artifact_id traceability
        batch = BankStatementBatch(
            firm_id=consent_artifact.firm_id,
            client_company_id=consent_artifact.client_company_id,
            consent_artifact_id=consent_artifact.consent_artifact_id,  # FR-20 traceability
            account_number_masked=masked_account_number,
            ifsc_code="HDFC0001234",
            bank_name="HDFC Bank",
            period_start=period_start,
            period_end=period_end,
            total_credits=12450000.00,
            total_debits=8400000.00,
            transaction_count=4
        )
        db.add(batch)
        db.flush()

        # Line item transactions
        txns_data = [
            {"date": "2026-07-05", "desc": "NEFT Credit - Customer Sales Payment", "amount": 5000000.00, "type": "CREDIT", "bal": 5000000.00},
            {"date": "2026-07-12", "desc": "RTGS Credit - Bulk Trader Receipt", "amount": 7450000.00, "type": "CREDIT", "bal": 12450000.00},
            {"date": "2026-07-18", "desc": "Vendor Payment - Steel Supply Co", "amount": 5000000.00, "type": "DEBIT", "bal": 7450000.00},
            # FR-23: Simulate duplicate payment transaction pattern for anomaly engine
            {"date": "2026-07-20", "desc": "Duplicate Vendor Payment - Office Rent", "amount": 100000.00, "type": "DEBIT", "bal": 7350000.00},
            {"date": "2026-07-20", "desc": "Duplicate Vendor Payment - Office Rent", "amount": 100000.00, "type": "DEBIT", "bal": 7250000.00},
        ]

        for t in txns_data:
            masked_desc = pii_masker.mask_text(t["desc"])
            txn_obj = BankTransaction(
                batch_id=batch.id,
                firm_id=consent_artifact.firm_id,
                client_company_id=consent_artifact.client_company_id,
                txn_date=t["date"],
                narration_masked=masked_desc,
                amount=t["amount"],
                txn_type=t["type"],
                balance_after=t["bal"]
            )
            db.add(txn_obj)

        db.commit()
        db.refresh(batch)
        logger.info(
            f"[MockAAProvider] Ingested BankStatementBatch '{batch.id}' "
            f"linked to consent_artifact_id '{consent_artifact.consent_artifact_id}'."
        )

        return batch
