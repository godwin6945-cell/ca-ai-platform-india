"""
Connector Security Audit Module — NFR-Security-4 & NFR-Security-7.

Run `run_security_checks()` at connector startup to verify all hardening
requirements are met before any Tally communication is established.
"""
import os
import logging
import sys
from typing import List

logger = logging.getLogger(__name__)

# ── NFR-Security-7: Tally Object-Type Allowlist ───────────────────────────────
# The connector requests ONLY these specific Tally object types.
# Any attempt to read or write outside this list raises SecurityViolationError.
# This enforces least-privilege: no blanket read/write access to Tally's data.
ALLOWED_TALLY_OBJECT_TYPES: List[str] = [
    "LEDGER",       # Chart of accounts — read-only sync
    "VOUCHER",      # Purchase / Payment / Journal — read for reconciliation; write only on CA approval
    "COMPANY",      # Company info — read-only to detect open company & TallyPrime version
    "STOCKITEM",    # Inventory items — read-only for line-item enrichment
]

ALLOWED_READ_TYPES:  List[str] = ["LEDGER", "VOUCHER", "COMPANY", "STOCKITEM"]
ALLOWED_WRITE_TYPES: List[str] = ["VOUCHER"]   # Writes only to VOUCHER, and only after explicit CA approval


class SecurityViolationError(Exception):
    """Raised when a caller attempts to access a Tally object type outside the allowlist."""
    pass


def assert_allowed_object_type(object_type: str, operation: str = "read") -> None:
    """
    NFR-Security-7 enforcement. Call before building any Tally XML envelope.

    :param object_type: Tally TDXML object type string (e.g. "LEDGER")
    :param operation:   "read" or "write"
    :raises SecurityViolationError: if the object_type is not in the allowlist for the operation
    """
    allowed = ALLOWED_READ_TYPES if operation == "read" else ALLOWED_WRITE_TYPES
    if object_type.upper() not in [t.upper() for t in allowed]:
        msg = (
            f"NFR-Security-7 VIOLATION: Connector attempted '{operation}' on Tally object "
            f"type '{object_type}'. Allowed {operation} types: {allowed}. "
            f"Least-privilege policy prohibits blanket access."
        )
        logger.critical(msg)
        raise SecurityViolationError(msg)


# ── NFR-Security-4: Automated Security Self-Checks ───────────────────────────

def _check_localhost_binding() -> bool:
    """Verify TALLY_HOST is exclusively localhost — never a remote host."""
    host = os.environ.get("TALLY_HOST", "localhost").lower().strip()
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    if host not in allowed_hosts:
        logger.critical(
            f"[SecurityAudit] FAIL — TALLY_HOST='{host}' is not localhost-only. "
            f"The connector MUST only connect to {allowed_hosts}. "
            f"A remote TALLY_HOST bypasses the local trust boundary."
        )
        return False
    logger.info(f"[SecurityAudit] PASS — TALLY_HOST='{host}' is localhost-bound.")
    return True


def _check_paired_token() -> bool:
    """Verify the connector has a paired authentication token configured."""
    token = os.environ.get("CONNECTOR_PAIRED_TOKEN", "").strip()
    if not token or len(token) < 32:
        logger.critical(
            "[SecurityAudit] FAIL — CONNECTOR_PAIRED_TOKEN is absent or too short (<32 chars). "
            "Paired-token auth is required per NFR-Security-4. "
            "Set CONNECTOR_PAIRED_TOKEN in the connector .env file."
        )
        return False
    logger.info("[SecurityAudit] PASS — CONNECTOR_PAIRED_TOKEN is configured.")
    return True


def _check_code_signing() -> bool:
    """
    Warn if the connector is not running from a code-signed executable.
    This is a best-effort check — a production deployment should verify via
    OS-level app whitelisting (Windows Defender Application Control / AppLocker).
    """
    # In a PyInstaller-built .exe the sys.frozen attribute is set
    if getattr(sys, "frozen", False):
        logger.info("[SecurityAudit] PASS — Running as a PyInstaller frozen executable (code-signed build path).")
        return True
    else:
        logger.warning(
            "[SecurityAudit] WARN — Not running as a frozen executable. "
            "In production, deploy only the PyInstaller-built, code-signed .exe. "
            "OS-level app whitelisting (AppLocker / WDAC) should restrict execution to signed binaries only."
        )
        return True   # warning only — does not block startup in dev


def _check_api_gateway_tls() -> bool:
    """Verify the CLOUD_API_URL uses HTTPS (TLS 1.3 is enforced at the requests/httpx layer)."""
    url = os.environ.get("CLOUD_API_URL", "https://localhost").strip()
    if not url.lower().startswith("https://"):
        logger.critical(
            f"[SecurityAudit] FAIL — CLOUD_API_URL='{url}' does not use HTTPS. "
            "All desktop↔cloud communication must use TLS 1.3 (NFR-Security-5). "
            "Set CLOUD_API_URL to an https:// endpoint."
        )
        return False
    logger.info(f"[SecurityAudit] PASS — CLOUD_API_URL uses HTTPS.")
    return True


def run_security_checks(fail_on_critical: bool = True) -> bool:
    """
    NFR-Security-4: Run all connector security self-checks at startup.

    :param fail_on_critical: If True (production), any FAIL check raises SystemExit.
                             If False (dev/test), logs errors but continues.
    :return: True if all checks pass, False if any failed.
    """
    logger.info("[SecurityAudit] Running connector security checks...")

    checks = [
        ("localhost_binding",   _check_localhost_binding),
        ("paired_token",        _check_paired_token),
        ("code_signing",        _check_code_signing),
        ("api_gateway_tls",     _check_api_gateway_tls),
    ]

    all_passed = True
    critical_failures = []

    for name, check_fn in checks:
        try:
            result = check_fn()
            if not result:
                all_passed = False
                critical_failures.append(name)
        except Exception as e:
            logger.error(f"[SecurityAudit] Check '{name}' raised exception: {e}")
            all_passed = False
            critical_failures.append(name)

    if critical_failures:
        logger.critical(
            f"[SecurityAudit] SECURITY AUDIT FAILED — {len(critical_failures)} check(s) failed: "
            f"{critical_failures}"
        )
        if fail_on_critical:
            raise SystemExit(
                f"Connector startup aborted due to security audit failure: {critical_failures}"
            )
    else:
        logger.info("[SecurityAudit] All security checks PASSED. Connector startup proceeding.")

    return all_passed
