"""
DPDP Act 2023 Consent Tracking Models — Section 5.4.
The canonical ORM is in app/models.py (ConsentRecord, ConsentPurpose).
This module re-exports them for ergonomic imports from the compliance package.
"""
from app.models import ConsentRecord, ConsentPurpose  # noqa: F401 (re-export)
