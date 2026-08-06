import requests
from typing import Dict, Any, List, Optional
from src.tally_xml_translator import TallyXmlTranslator
from src.pairing_manager import PairingManager
from src.offline_queue import OfflineSyncQueue

class TallyGatewayClient:
    """
    Production-grade Tally Prime (Release 4.0+) Desktop Connector Gateway Client.
    Hard-bound to localhost (127.0.0.1). Refuses connections to remote hosts.
    Enforces paired authentication token.
    Never auto-posts vouchers without explicit user approval token.
    """
    def __init__(self, host: str = "127.0.0.1", port: int = 9000, pairing_token: Optional[str] = None):
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("SECURITY VIOLATION: Tally Connector must bind strictly to local interface (127.0.0.1). Remote connections strictly prohibited.")
        
        self.host = "127.0.0.1"
        self.port = port
        self.base_url = f"http://{self.host}:{self.port}"
        
        self.pairing_token = pairing_token
        self.offline_queue = OfflineSyncQueue()

    def _verify_pairing(self):
        """Verifies pairing status before executing Tally operations."""
        if not self.pairing_token or not PairingManager.verify_pairing_token(self.pairing_token):
            raise PermissionError("SECURITY VIOLATION: Connector is not paired with this Tally instance or token is invalid.")

    def _send_xml_request(self, xml_payload: str, timeout: float = 5.0) -> str:
        """Sends raw XML payload to local Tally Prime XML HTTP gateway."""
        headers = {"Content-Type": "text/xml; charset=utf-8"}
        try:
            response = requests.post(self.base_url, data=xml_payload.encode("utf-8"), headers=headers, timeout=timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            raise ConnectionError(f"Failed to communicate with local Tally Gateway at {self.base_url}: {str(e)}")

    def check_version_compatibility(self) -> Dict[str, Any]:
        """
        Queries Tally version and verifies Tally Prime 4.0+ compliance.
        Rejects Tally.ERP 9.
        """
        xml_req = TallyXmlTranslator.build_version_check_request()
        try:
            xml_resp = self._send_xml_request(xml_req)
            return TallyXmlTranslator.parse_version_response(xml_resp)
        except Exception as e:
            return {"compatible": False, "version": "Unavailable", "error": str(e)}

    def get_loaded_companies(self) -> Dict[str, Any]:
        """
        Detects open/loaded companies in Tally Prime.
        Surfaces 'no company loaded' status if empty.
        """
        self._verify_pairing()
        xml_req = TallyXmlTranslator.build_company_list_request()
        try:
            xml_resp = self._send_xml_request(xml_req)
            companies = TallyXmlTranslator.parse_company_list_response(xml_resp)
            if not companies:
                return {"status": "NO_COMPANY_LOADED", "companies": [], "message": "No company is currently open in Tally Prime."}
            return {"status": "SUCCESS", "companies": companies, "message": f"{len(companies)} company(ies) loaded."}
        except Exception as e:
            return {"status": "ERROR", "companies": [], "message": str(e)}

    def fetch_ledgers(self, company_name: str) -> List[Dict[str, Any]]:
        """Fetches ledger masters for a specific open company in Tally."""
        self._verify_pairing()
        xml_req = TallyXmlTranslator.build_fetch_ledgers_request(company_name)
        xml_resp = self._send_xml_request(xml_req)
        return TallyXmlTranslator.parse_ledgers_response(xml_resp)

    def post_voucher(
        self,
        firm_id: str,
        client_company_id: str,
        company_name: str,
        voucher_type: str,
        date_str: str,
        narration: str,
        idempotency_key: str,
        ledger_entries: List[Dict[str, Any]],
        human_approval_token: str
    ) -> Dict[str, Any]:
        """
        Imports a new voucher into Tally Prime.
        HARD SAFETY REQUIREMENT: Must provide human approval token.
        If offline, enqueues item into OfflineSyncQueue for asynchronous sync.
        """
        if not human_approval_token:
            raise PermissionError("HUMAN APPROVAL REQUIRED: Auto-posting vouchers without explicit human approval is prohibited.")
        
        self._verify_pairing()

        xml_req = TallyXmlTranslator.build_post_voucher_request(
            company_name=company_name,
            voucher_type=voucher_type,
            date_str=date_str,
            narration=narration,
            idempotency_key=idempotency_key,
            ledger_entries=ledger_entries
        )

        try:
            xml_resp = self._send_xml_request(xml_req)
            result = TallyXmlTranslator.parse_post_voucher_response(xml_resp)
            return result
        except ConnectionError:
            # Cloud/Tally Connection Offline: Enqueue locally
            enqueued = self.offline_queue.enqueue_voucher(
                idempotency_key=idempotency_key,
                firm_id=firm_id,
                client_company_id=client_company_id,
                company_name=company_name,
                voucher_type=voucher_type,
                payload={
                    "date_str": date_str,
                    "narration": narration,
                    "ledger_entries": ledger_entries,
                    "approval_token": human_approval_token
                }
            )
            return {
                "success": False,
                "created": 0,
                "offline_enqueued": enqueued,
                "message": "Local Tally Gateway offline/unreachable. Voucher queued locally for idempotent sync on reconnect."
            }

    def process_offline_queue(self, check_tally_direct_edits: bool = True) -> Dict[str, Any]:
        """
        Asynchronously flushes enqueued offline vouchers on reconnect using idempotency.
        Enforces Issue #5 rule: Tally wins if directly edited in Tally after queued change creation.
        """
        self._verify_pairing()
        pending = self.offline_queue.get_pending_vouchers()
        processed_count = 0
        superseded_count = 0
        failed_count = 0

        for item in pending:
            payload = item["payload"]
            
            # Check for conflict if enabled (direct edit in Tally after created_at)
            if check_tally_direct_edits and payload.get("tally_last_altered_at"):
                queued_time = item.get("created_at")
                tally_time = payload.get("tally_last_altered_at")
                if tally_time and queued_time and tally_time > queued_time:
                    self.offline_queue.mark_superseded(
                        item["idempotency_key"],
                        reason=f"Voucher directly edited in Tally at {tally_time} (queued at {queued_time}). Queue change superseded."
                    )
                    superseded_count += 1
                    continue

            xml_req = TallyXmlTranslator.build_post_voucher_request(
                company_name=item["company_name"],
                voucher_type=item["voucher_type"],
                date_str=payload["date_str"],
                narration=payload["narration"],
                idempotency_key=item["idempotency_key"],
                ledger_entries=payload["ledger_entries"]
            )
            try:
                xml_resp = self._send_xml_request(xml_req)
                res = TallyXmlTranslator.parse_post_voucher_response(xml_resp)
                if res.get("success"):
                    self.offline_queue.mark_completed(item["idempotency_key"])
                    processed_count += 1
                else:
                    failed_count += 1
            except Exception:
                failed_count += 1

        return {
            "processed": processed_count,
            "superseded": superseded_count,
            "failed": failed_count,
            "remaining": len(pending) - (processed_count + superseded_count)
        }

