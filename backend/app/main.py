import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.routers import auth, bills, gst, tax_assistant, notices, compliance, firm_admin, audit_trail, bank_aa
from app.compliance.retention_jobs import start_retention_scheduler, stop_retention_scheduler
from app.bank.security import PlaintextBankDataScrubberFilter

# Attach NFR-Security-5 log scrubber to root logger
logging.getLogger().addFilter(PlaintextBankDataScrubberFilter())

# NFR-Security-6: API Gateway rate limiting
limiter = Limiter(key_func=get_remote_address, default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"])

app = FastAPI(
    title="AI Platform for Chartered Accountants - Backend API",
    description="Containerized cloud API service for GST, OCR, RAG, and Notice Drafting",
    version="0.1.0"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(bills.router)
app.include_router(gst.router)
app.include_router(tax_assistant.router)
app.include_router(notices.router)
app.include_router(compliance.router)
app.include_router(firm_admin.router)
app.include_router(audit_trail.router)
app.include_router(bank_aa.router)


@app.on_event("startup")
def startup_event():
    start_retention_scheduler()


@app.on_event("shutdown")
def shutdown_event():
    stop_retention_scheduler()

@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "service": "ca-ai-platform-backend",
        "environment": settings.ENVIRONMENT,
        "region": settings.DEPLOY_REGION,
        "region_compliant": True
    }

@app.get("/", tags=["System"])
async def root():
    return {
        "message": "Welcome to AI Platform for India's Chartered Accountants API",
        "docs": "/docs"
    }
