# Multi-Agent Corrective RAG (CRAG) & Enterprise ATS Portal

An **Enterprise Applicant Tracking System (ATS) Portal** integrated with a **Multi-Agent Corrective Retrieval-Augmented Generation (CRAG)** platform powered by **LangGraph**.

> **GitHub Repository:** https://github.com/HamidMajeed23/Multi-Agent-Corrective-RAG-CRAG-Enterprise-ATS-Portal

The system delivers two major capabilities inside one cohesive platform:
1. **Hiring & Resume Intelligence (ATS Portal):** Role-based job management, deterministic + AI resume evaluation (PDF, DOCX, TXT), formatting audits, weak-bullet detection & AI rewriting, candidate leaderboards, and semantic candidate search.
2. **Grounded Knowledge Assistant (Multi-Agent CRAG):** Multi-format document ingestion with OCR fallback, hybrid retrieval (Dense + BM25 + RRF), neural cross-encoder re-ranking, autonomous query rewriting, faithfulness/hallucination verification, citation checking, and SSE streaming Q&A.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Highlights](#key-highlights)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Core Modules](#core-modules)
  - [1. Authentication, RBAC & Security](#1-authentication-rbac--security)
  - [2. Enterprise ATS Portal](#2-enterprise-ats-portal)
  - [3. Multi-Format Document Ingestion Pipeline](#3-multi-format-document-ingestion-pipeline)
  - [4. Hybrid Retrieval & Context Optimization](#4-hybrid-retrieval--context-optimization)
  - [5. Multi-Agent CRAG Workflow](#5-multi-agent-crag-workflow)
- [API Endpoints Overview](#api-endpoints-overview)
- [Evaluation & Benchmarks](#evaluation--benchmarks)
- [Environment Configuration](#environment-configuration)
- [Local Setup & Running](#local-setup--running)
- [Docker Compose Setup](#docker-compose-setup)
- [Service Ports](#service-ports)
- [Troubleshooting](#troubleshooting)
- [Security Hardening Notes](#security-hardening-notes)
- [Author / Project Information](#author--project-information)

---

## Project Overview

This repository combines **intelligent hiring workflows** with **self-correcting document-grounded QA**:

- **For Candidates:** Sign up, browse open roles, upload resumes (PDF, DOCX, TXT), receive weighted ATS scores with skill/education/experience breakdowns, inspect formatting audits, review evidence snippets, and rewrite weak resume bullets with AI.
- **For Recruiters & Admins:** Create jobs (via text or uploaded JD files), close/reopen jobs, inspect ranked candidate leaderboards, run semantic candidate search, upload internal knowledge documents, and ask cited, verified questions through the CRAG assistant.
- **For Admins:** Manage recruiter accounts (create, list, revoke/restore access, reset passwords) and review audit logs of sensitive platform actions.

---

## Key Highlights

- **Role-Based Access Control (RBAC):** Distinct `candidate`, `recruiter`, and `admin` roles with JWT authentication (`HS256`) and `bcrypt` password hashing.
- **Password Reset Flows:** Candidate self-service reset (15-minute short-lived token) and admin-assisted recruiter password reset with audit logging.
- **Audit Logging:** Tracks sensitive actions (recruiter creation, access revoke/restore, password resets, job status toggles, deletions) with actor email, action, target, and timestamp.
- **4-Stage Resume Evaluation Pipeline:** Structured LLM parsing, deterministic formatting & skill/education matching, hybrid (Dense + BM25 + RRF) experience evidence scoring, and grounded gap analysis.
- **Bullet Audit & AI Rewriter:** Automatically flags weak starters, filler phrases, and missing metrics (`weak_bullet` vs `minor_polish`), then offers truthful, job-tailored rewrites with rationale and copy support.
- **Job Leaderboard & Semantic Candidate Search:** Ranks candidates per job by overall ATS score and supports natural-language candidate search with minimum score filtering.
- **Corrective RAG (CRAG) with LangGraph:** Stateful graph with Query Analyzer, Hybrid Retriever, Relevance Grader, Query Rewriter (loop-safe retry budget), Answer Generator, Faithfulness Verifier, and Citation Checker.
- **Multi-Format Ingestion + OCR Fallback:** Supports `PDF`, `DOCX`/`DOC`, `TXT`, `MD`, `CSV`, `JSON`, and `LOG`, with vision OCR fallback for scanned/image-only PDFs and MD5 deduplication.
- **Hybrid Retrieval & Cross-Encoder Re-ranking:** Dense Qdrant search + BM25 lexical search + weighted Reciprocal Rank Fusion (RRF) + `cross-encoder/ms-marco-MiniLM-L-6-v2` re-ranking.
- **SSE Streaming Chat:** Real-time Server-Sent Events streaming emitting node updates, citations, verification metrics, tokens, and final payload.
- **Evaluation Suite:** 30-case benchmark dataset, RAGAS-style evaluation runner, and chunk-size/overlap sweep experiments.

---

## Technology Stack

| Layer | Technology |
|---|---|
| LLM | Google Gemini (`gemini-2.0-flash`) via Google AI Studio API |
| Agent Framework | LangGraph |
| LLM / RAG Framework | LangChain |
| Backend | FastAPI (Python 3.11+) |
| Frontend | Next.js / React |
| Vector Database | Qdrant (with disk/in-memory fallbacks) |
| Primary Database | PostgreSQL (with SQLite fallback) |
| Cache / State | Redis (optional) |
| Auth & Security | JWT (`HS256`), `bcrypt`, RBAC, Audit Logging |
| Embeddings | Local `BAAI/bge-small-en-v1.5` (384-dim) |
| Sparse Retrieval | BM25 |
| Ranking Fusion | Reciprocal Rank Fusion (RRF) |
| Re-ranking | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| Streaming | Server-Sent Events (SSE) |
| Containerization | Docker / Docker Compose |

---

## System Architecture

```text
                       ┌────────────────────────────┐
                       │        Next.js UI          │
                       │  ATS Portal  |  CRAG Chat  │
                       └─────────────┬──────────────┘
                                     │ HTTP / SSE (Bearer JWT)
                                     ▼
                       ┌────────────────────────────┐
                       │        FastAPI API         │
                       │  Auth / RBAC / Audit Logs  │
                       └──────┬──────────────┬──────┘
                              │              │
               ┌──────────────▼─┐          ┌─▼──────────────┐
               │  ATS Pipeline  │          │ LangGraph CRAG │
               │ Parse & Audit  │          │ Analyze/Retrv  │
               │ Skill/Edu Match│          │ Grade/Rewrite  │
               │ Hybrid Scoring │          │ Gen/Verify/Cite│
               │ Bullet Rewriter│          └─┬──────────────┘
               └──────┬─────────┘            │
                      │         ┌────────────┴────────────┐
                      ▼         ▼                         ▼
             ┌───────────────────────┐           ┌─────────────────┐
             │   Qdrant Vector DB    │           │  Google Gemini  │
             │ (Docs / Jobs / Resume)│           │       LLM       │
             └──────────┬────────────┘           └─────────────────┘
                        │
             ┌──────────▼────────────┐           ┌─────────────────┐
             │  PostgreSQL / SQLite  │           │      Redis      │
             │ Users, Jobs, Audits,  │           │  Cache / State  │
             │ Resumes, Chat History │           └─────────────────┘
             └───────────────────────┘
```

---

## Core Modules

### 1. Authentication, RBAC & Security

- **Candidate Sign-Up:** Public registration is restricted to the `candidate` role to prevent privilege escalation. Emails are normalized, duplicates are rejected, and passwords are `bcrypt`-hashed.
- **Sign-In & Sessions:** Verifies credentials and `is_active` status, issuing a signed HS256 JWT. Frontend stores the token in `sessionStorage` and attaches it as a Bearer header on protected requests.
- **Password Reset:**
  - **Candidates:** Self-service forgot-password flow generates a short-lived (15-minute) reset token (generic response for non-candidate accounts to reduce enumeration).
  - **Recruiters:** Admin-assisted direct password reset with audit logging.
- **Admin Recruiter Management:** Create recruiter accounts, list accounts, revoke/restore access (with self-revocation protection), and inspect audit logs.
- **Transport & App Controls:** CORS middleware, process-time response header, global exception handler (hides internal stack traces), and file extension/type validation.

### 2. Enterprise ATS Portal

- **Job Management (Recruiter/Admin):** Create jobs manually or by extracting JD text from `PDF`, `DOCX`, or `TXT`. Each job is semantically indexed in a dedicated Qdrant collection. Toggle status (open/close); permanent delete is admin-only (audit-logged).
- **Resume Evaluation Pipeline (4 Stages):**
  1. **Extraction & Cleaning:** Saves file, extracts text, and removes noise/unicode artifacts.
  2. **Parse & Formatting Audit:** Extracts structured JSON (skills, experience, education, projects, certifications) and runs deterministic checks for standard sections, email presence, tables, short-text warnings, and quantified bullets.
  3. **Skill & Education Matching:** Weighted deterministic match (80% required / 20% preferred skills when preferred skills are specified) plus degree tier comparison.
  4. **Hybrid Experience Scoring & Gap Analysis:** Dense + BM25 + RRF over resume chunks to gather top evidence snippets, compute the weighted overall ATS score, and generate grounded gap analysis + 4 improvement tips.
- **Bullet Audit & AI Rewriter:** Flags weak bullets and filler words, then rewrites selected bullets truthfully using target job context (with added keywords and rationale).
- **Leaderboard & Semantic Search:** Ranked candidate leaderboard per job (admin can delete evaluations) and natural-language candidate search with minimum score filter.

### 3. Multi-Format Document Ingestion Pipeline

- **Supported Formats:** `PDF`, `DOCX`, `DOC`, `TXT`, `MD`, `CSV`, `JSON`, `LOG`.
- **OCR Fallback:** Scanned/image-only PDFs extract page images for vision OCR fallback; truly empty/unusable files are flagged instead of generating fake answers.
- **Cleaning & Chunking:** Unicode normalization, hyphenated line-break repair, control-character removal, boilerplate page-number stripping, token-aware recursive splitting with overlap, MD5 page/chunk deduplication, and metadata context injection (`document`, `page`, `chunk_index`).
- **Embeddings & Storage:** Local `BAAI/bge-small-en-v1.5` (384-dim) with optional provider support and deterministic fallback; persisted in Qdrant with dimension-mismatch handling.

### 4. Hybrid Retrieval & Context Optimization

- **Hybrid Search + RRF:** Combines dense vector similarity with BM25 lexical search using weighted Reciprocal Rank Fusion.
- **Neural Re-ranking:** Re-ranks top candidates using `cross-encoder/ms-marco-MiniLM-L-6-v2` (with heuristic fallback).
- **Context Budget:** Removes duplicate/low-quality chunks and enforces a strict character budget before generation.

### 5. Multi-Agent CRAG Workflow

```mermaid
flowchart TD
    Start([START]) --> Analyzer[1. Query Analyzer]
    Analyzer -->|DIRECT_CHAT| Direct[Direct Answer]
    Analyzer -->|RAG_SEARCH / SUMMARY| Retriever[2. Hybrid Retriever]
    Retriever --> Grader[3. Relevance Grader]
    Grader -->|Relevant| Generator[5. Answer Generator]
    Grader -->|Weak / Empty| Rewriter[4. Query Rewriter]
    Rewriter -->|Bounded Retry| Retriever
    Generator --> Verifier[6. Faithfulness Verifier]
    Verifier --> Citations[7. Citation Checker]
    Citations --> End([END])
    Direct --> End
```

- **Analyzer:** Classifies intent (`RAG_SEARCH`, `DIRECT_CHAT`, `SUMMARY`) with structured LLM output and offline heuristic fallback.
- **Grader & Rewriter:** Evaluates chunk relevance and expands weak queries within a bounded retry budget to prevent infinite loops.
- **Generator:** Produces grounded answers with inline `[Doc: name, Page: N]` citations (supports indexed corpus inventory queries).
- **Verifier & Citation Checker:** Audits faithfulness/hallucinations (LLM + token-overlap fallback) and validates/cleans inline citation markers against retrieved sources.
- **Persistence:** Saves user/assistant messages, citations, and traces in the DB; supports SSE streaming.

---

## API Endpoints Overview

> Interactive Swagger docs are available at `http://localhost:8000/docs`.

| Domain | Typical Endpoints | Access |
|---|---|---|
| **Auth** | Sign-up, Sign-in, Current User, Forgot/Reset Password | Public / Authenticated |
| **Admin** | Recruiter Create/List/Revoke/Restore, Password Reset, Audit Logs | Admin |
| **ATS Jobs** | Create (text/file), List, Toggle Status, Delete | Recruiter / Admin |
| **ATS Resumes** | Evaluate Resume, Bullet Audit & Rewrite, Leaderboard, Semantic Search | Candidate / Recruiter / Admin |
| **Documents** | `POST /api/v1/documents/upload`, `GET /api/v1/documents`, `DELETE /api/v1/documents/{id}` | Recruiter / Admin |
| **CRAG Chat** | `POST /api/v1/chat`, `POST /api/v1/chat/stream`, `GET /api/v1/chat/history/{session_id}` | Authenticated |
| **Health** | `GET /api/v1/health`, `GET /api/v1/health/chat` | Public |

---

## Evaluation & Benchmarks

The `evaluation/` directory includes:
- A **30-case benchmark dataset** (`evaluation/dataset.json`) covering factual, multi-hop, citation-specific, out-of-scope, ambiguous, and adversarial prompts.
- A **RAGAS-style evaluation runner** (`evaluation/evaluate_ragas.py`) measuring **Recall@K**, **Precision@K**, **Faithfulness**, **Answer Relevance**, and **Citation Correctness**.
- Chunk-size and overlap sweep scripts/reports for tuning ingestion.

Run the evaluation suite from the project root:

```bash
python evaluation/evaluate_ragas.py
```

Results are written to `evaluation/evaluation_results.json` and `evaluation/evaluation_results.md`.

---

## Environment Configuration

Copy `.env.example` to `.env` in the project root and set your values (never commit `.env`):

```env
# LLM Configuration
GOOGLE_API_KEY=your_google_ai_studio_api_key_here
LLM_PROVIDER=google
LLM_MODEL=gemini-2.0-flash

# Embeddings & Retrieval
EMBEDDING_PROVIDER=local
LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIM=384
RETRIEVAL_TOP_K=5
SIMILARITY_SCORE_THRESHOLD=0.7

# Storage & Databases
USE_SQLITE_FALLBACK=true
USE_LOCAL_QDRANT_STORAGE=true
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/rag_db
ASYNC_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/rag_db
REDIS_URL=redis://localhost:6379/0

# Ingestion Parameters
CHUNK_SIZE=500
CHUNK_OVERLAP=50
```

---

## Local Setup & Running

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- Docker Desktop (optional, for PostgreSQL/Redis/Qdrant)
- Google AI Studio API key

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

*(If your import structure runs from the project root, use `python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000`.)*

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

### 3. Infrastructure (Optional via Docker)

```bash
docker compose up -d postgres redis qdrant
```

---

## Docker Compose Setup

Start the full stack:

```bash
docker compose up --build
```

Stop the stack:

```bash
docker compose down
```

---

## Service Ports

| Service | Port | URL |
|---|---:|---|
| Frontend (Next.js) | `3000` | `http://localhost:3000` |
| Backend (FastAPI) | `8000` | `http://localhost:8000` |
| Swagger Docs | `8000` | `http://localhost:8000/docs` |
| Qdrant HTTP | `6333` | `http://localhost:6333/dashboard` |
| Qdrant gRPC | `6334` | — |
| PostgreSQL | `5432` | — |
| Redis | `6379` | — |

---

## Troubleshooting

- **PowerShell activation blocked:** Activate via Command Prompt (`.venv\Scripts\activate`) or update your user execution policy.
- **`GOOGLE_API_KEY` error:** Confirm `.env` exists in the project root with a valid key and restart the backend.
- **Slow first request:** Local models (`BAAI/bge-small-en-v1.5` and `cross-encoder/ms-marco-MiniLM-L-6-v2`) download and warm up on first run.
- **Scanned PDF extraction empty:** Ensure Google API key is configured for vision OCR fallback or provide a text-based PDF/DOCX/TXT.
- **Service connection issues:** Check `docker compose ps` and `docker compose logs <service>`.

---

## Security Hardening Notes

Before deploying to production, review and address:
1. Move candidate password reset tokens from in-memory storage to Redis/PostgreSQL so they persist across restarts and multiple workers.
2. Audit all ATS and legacy `/api` compatibility endpoints to ensure consistent authentication and role-based dependencies.
3. Replace wildcard CORS or permissive fallback configs with explicit allowed origins and production secrets.

---

## Author / Project Information

- **Project:** Multi-Agent Corrective RAG (CRAG) & Enterprise ATS Portal
- **Backend:** FastAPI + LangChain + LangGraph
- **Frontend:** Next.js / React
- **Vector Store:** Qdrant
- **Database:** PostgreSQL / SQLite fallback
- **Cache & State:** Redis
- **LLM:** Google Gemini via Google AI Studio
- **Embeddings:** Local `BAAI/bge-small-en-v1.5`
- **Re-ranking:** `cross-encoder/ms-marco-MiniLM-L-6-v2`