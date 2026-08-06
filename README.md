# AI Platform for India's Chartered Accountants

A Tally Prime–integrated, hybrid-cloud AI automation suite built specifically for Indian CA firms.

## System Architecture

```
Tally Prime Desktop  <--->  Local Sync Client (signed .exe)  <--->  Secure API Gateway (India region)
 (Port 9000, XML/HTTP)        (Local approval logic)                (AWS ap-south-1 / GCP asia-south1)
                                                                                  |
                                                                                  +---> Cloud AI Services
                                                                                  |
                                                                             Web Dashboard
                                                                       (Next.js Review & Approval UI)
```

### Three Cooperating Components
1. **Desktop Connector**: Signed Windows executable running locally alongside Tally Prime. Interacts with Tally's XML/HTTP local gateway (`localhost:9000`). **Never auto-posts data to Tally without human approval**.
2. **Cloud Backend**: Containerized FastAPI services hosted in India region (`ap-south-1` / `asia-south1`) for DPDP Act 2023 compliance. Handles OCR, GST reconciliation, RAG, and notice drafting.
3. **Web Dashboard**: Next.js (React) application where CAs and articles review and approve AI outputs before entries touch Tally's ledger.

---

## Technical Stack
- **Desktop Connector**: Python + PyInstaller (compiled signed `.exe`)
- **API & Backend**: Python FastAPI + Uvicorn
- **Database**: PostgreSQL (Row-Level Security / RLS enabled)
- **Vector DB**: Qdrant
- **OCR / Vision**: Pluggable interface (PaddleOCR / Llama-3.2-Vision class)
- **LLM / RAG**: Pluggable interface (LangChain / Llama-3 class models)
- **Frontend**: Next.js (App Router), Tailwind CSS, Lucide Icons, TanStack Query, TanStack Table, React Hook Form, Zod
- **Hosting Region**: AWS `ap-south-1` or GCP `asia-south1` (Hard requirement for DPDP Act 2023 compliance)

---

## Monorepo Layout
- `/backend`: FastAPI cloud application
- `/connector`: Desktop connector Python source & PyInstaller build scripts
- `/frontend`: Next.js Web Dashboard
- `/infra`: IaC / Deployment configurations
- `/docs`: Architecture and security documentation

---

## Setup & Running

### Backend
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Connector
```bash
cd connector
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python -m src.main
```
To build executable:
```bash
pyinstaller connector.spec
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
