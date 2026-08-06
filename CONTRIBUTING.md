# Contributing Guidelines & PII Compliance Rules

## CRITICAL: PII Masking & Data Residency Requirement

All code and contributions to this repository MUST strictly follow the DPDP Act 2023 compliance guidelines:

1. **PII Masking Layer**:
   - **ALL** AI-touching code paths (LLM prompts, OCR payloads, vector embeddings, external API calls) **MUST** route through the central PII masking layer before any outbound network call or external model invocation.
   - Unmasked Taxpayer Identification (PAN), GSTIN, Aadhaar, Bank Details, Client Names, and monetary transactions must never leave the local boundary without explicit anonymization or masking.

2. **Data Residency**:
   - Production cloud infrastructure and database instances must strictly be provisioned in India regions (`ap-south-1` or `asia-south1`).
   - Hard startup validation is enforced in the backend config to prevent execution in non-compliant cloud regions in `production` mode.

3. **Human-in-the-Loop for Tally Posting**:
   - The Desktop Connector **must never** automatically post vouchers or modified ledgers directly into Tally Prime without human review and explicitly signed approval from the Web Dashboard.
