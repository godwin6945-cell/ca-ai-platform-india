import os
from typing import Set
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ALLOWED_INDIA_REGIONS: Set[str] = {
    "ap-south-1",   # AWS Mumbai
    "asia-south1",  # GCP Mumbai
    "asia-south2",  # GCP Delhi
}

class Settings(BaseSettings):
    ENVIRONMENT: str = "development"  # development, staging, production
    AWS_REGION: str = "ap-south-1"
    GCP_REGION: str = "asia-south1"
    DEPLOY_REGION: str = "ap-south-1"
    PORT: int = 8000
    HOST: str = "0.0.0.0"

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/ca_platform_db"
    GEMINI_API_KEY: str = ""
    JWT_SECRET_KEY: str = "super-secret-jwt-key-change-in-production-dpdp-2023"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # ── NFR-Security-5: Encryption ────────────────────────────────────────────
    # TLS 1.3 enforced for all data in transit (desktop↔cloud, dashboard↔backend).
    # TLS version is asserted at startup in production; configure via reverse proxy/ALB.
    TLS_MIN_VERSION: str = "TLS1.3"
    # AES-256-GCM for all data at rest — enforced at the storage layer (RDS, S3, GCS).
    ENCRYPTION_AT_REST_ALGORITHM: str = "AES-256-GCM"

    # ── DPDP Act 2023 — LLM Vendor Compliance (Section 5.4) ──────────────────
    # At least ONE of these must be True in production, or startup fails.
    # LLM_VENDOR_NO_TRAINING_CLAUSE: the contracted LLM vendor (OpenAI/Anthropic/etc.)
    #   has a signed no-training-on-customer-data clause.
    # LLM_SELF_HOSTED: the LLM runs within the firm's own VPC (no data leaves).
    LLM_VENDOR_NO_TRAINING_CLAUSE: bool = False
    LLM_SELF_HOSTED: bool = False

    # ── NFR-Security-6: Rate Limiting ────────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 100  # Requests per IP per minute

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @field_validator("DEPLOY_REGION")
    @classmethod
    def validate_region(cls, v: str, info) -> str:
        env = os.getenv("ENVIRONMENT", "development").lower()
        if env == "production":
            if v not in ALLOWED_INDIA_REGIONS:
                raise ValueError(
                    f"CRITICAL SECURITY VIOLATION: Deploy region '{v}' is not an approved India region "
                    f"for production deployment under DPDP Act 2023 compliance. "
                    f"Allowed regions: {', '.join(sorted(ALLOWED_INDIA_REGIONS))}"
                )
        return v

    @model_validator(mode="after")
    def validate_llm_compliance(self) -> "Settings":
        """
        DPDP Act 2023 — Section 5.4 LLM Vendor Compliance Guard.
        In production, at least one of:
          • LLM_VENDOR_NO_TRAINING_CLAUSE=true  (vendor contract confirmed)
          • LLM_SELF_HOSTED=true                (self-hosted within VPC)
        must be set, or startup is aborted.
        """
        if self.ENVIRONMENT.lower() == "production":
            if not self.LLM_VENDOR_NO_TRAINING_CLAUSE and not self.LLM_SELF_HOSTED:
                raise ValueError(
                    "DPDP Act 2023 COMPLIANCE VIOLATION: Neither LLM_VENDOR_NO_TRAINING_CLAUSE "
                    "nor LLM_SELF_HOSTED is True. In production, you must confirm either: "
                    "(1) your LLM vendor contract includes a no-training-on-customer-data clause, "
                    "or (2) the LLM is self-hosted within the tenant's processing boundary. "
                    "Set LLM_VENDOR_NO_TRAINING_CLAUSE=true or LLM_SELF_HOSTED=true in your environment."
                )
        return self

settings = Settings()

