"""
NFR-Security-5 Bank Data Decryption & Log-Scrubbing Security Layer.

Security Contract:
  1. Bank data received via Account Aggregator MUST be decrypted strictly inside
     the tenant's isolated processing boundary.
  2. Plaintext bank account numbers, unmasked narrations, or raw bank payloads
     MUST NEVER be logged in plaintext at any point in the pipeline.

This module provides:
  • PlaintextBankDataScrubberFilter: logging Filter attached to root logger
    that redacts raw 8-18 digit account numbers & PII from all log output.
  • sanitize_log_message(): string helper to scrub sensitive bank data.
"""
import logging
import re
from typing import Any, Dict

logger = logging.getLogger(__name__)

# Regex for unmasked bank account numbers (8-18 consecutive digits)
_BANK_ACC_REGEX = re.compile(r"\b(?<!\d)\d{8,18}(?!\d)\b")
# Regex for unmasked Aadhaar numbers
_AADHAAR_REGEX  = re.compile(r"\b[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}\b")
# Regex for unmasked PANs
_PAN_REGEX      = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b")


def sanitize_log_message(message: str) -> str:
    """Scrubs unmasked bank account numbers, PANs, and Aadhaar numbers from a log message string."""
    if not isinstance(message, str):
        return message

    msg = _BANK_ACC_REGEX.sub("<BANK_ACCOUNT_REDACTED>", message)
    msg = _AADHAAR_REGEX.sub("<AADHAAR_REDACTED>", msg)
    msg = _PAN_REGEX.sub("<PAN_REDACTED>", msg)
    return msg


class PlaintextBankDataScrubberFilter(logging.Filter):
    """
    Logging Filter attached to backend app loggers to ensure no raw plaintext
    bank details, account numbers, or unmasked narrations bleed into stdout/stderr/files.
    """
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = sanitize_log_message(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    sanitize_log_message(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: sanitize_log_message(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True
