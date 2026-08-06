import json
import os
import secrets
import socket
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

PAIRING_FILE_PATH = os.path.join(os.path.expanduser("~"), ".tally_connector_pairing.json")

class PairingManager:
    """
    NFR-Security-4: Manages token pairing with local Tally instance and localhost port-scan checks.
    """

    @staticmethod
    def generate_local_pairing_token() -> str:
        """Generates a secure locally issued auth token during install/setup."""
        token = f"TALLY-PAIR-{secrets.token_hex(24)}"
        data = {
            "pairing_token": token,
            "target_host": "127.0.0.1",
            "target_port": 9000,
            "created_at": os.name
        }
        with open(PAIRING_FILE_PATH, "w") as f:
            json.dump(data, f, indent=2)
        logger.info(f"Local pairing token created at {PAIRING_FILE_PATH}")
        return token

    @staticmethod
    def get_stored_pairing() -> Optional[Dict[str, Any]]:
        """Retrieves stored pairing configuration if present."""
        if not os.path.exists(PAIRING_FILE_PATH):
            return None
        try:
            with open(PAIRING_FILE_PATH, "r") as f:
                return json.load(f)
        except Exception:
            return None

    @staticmethod
    def verify_pairing_token(token: str) -> bool:
        """Verifies provided token against stored pairing file."""
        stored = PairingManager.get_stored_pairing()
        if not stored:
            return False
        return secrets.compare_digest(stored.get("pairing_token", ""), token)

    @staticmethod
    def perform_localhost_port_scan(port: int = 9000) -> Dict[str, Any]:
        """
        Executes a local port-scan check confirming port 9000 is bound strictly
        to the local interface (127.0.0.1) and NOT exposed publicly.
        """
        # Test 1: Localhost connectivity
        sock_local = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock_local.settimeout(2.0)
        local_result = sock_local.connect_ex(("127.0.0.1", port))
        sock_local.close()
        
        is_local_open = (local_result == 0)

        # Test 2: Check if bound to 0.0.0.0 (public interfaces)
        # Attempt binding to local port externally
        is_strictly_local = True
        try:
            # Try to connect via local hostname / external IP if available
            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)
            if local_ip != "127.0.0.1":
                sock_ext = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock_ext.settimeout(1.0)
                ext_result = sock_ext.connect_ex((local_ip, port))
                sock_ext.close()
                if ext_result == 0:
                    is_strictly_local = False
        except Exception:
            pass

        return {
            "port": port,
            "is_reachable_on_localhost": is_local_open,
            "is_strictly_localhost_bound": is_strictly_local,
            "status": "PASS" if is_local_open and is_strictly_local else "WARNING_PUBLIC_EXPOSURE" if not is_strictly_local else "CLOSED"
        }
