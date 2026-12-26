# Enterprise Corrective RAG (CRAG) System

An advanced **Corrective Retrieval-Augmented Generation (CRAG)** system for document-grounded question answering with an autonomous, self-correcting LangGraph workflow.

> **GitHub Repository:** https://github.com/HamidMajeed23/Enterprise-CRAG-System

The system combines **LangChain**, **LangGraph**, **FastAPI**, **Next.js**, **Qdrant**, **PostgreSQL**, **Redis**, a **local BAAI/bge-small-en-v1.5 embedding model**, and **Google Gemini via AI Studio** to provide intelligent retrieval, corrective query rewriting, hallucination verification, and structured document citations.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Highlights](#key-highlights)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Agentic Execution Graph](#agentic-execution-graph)
- [Core Features](#core-features)
- [Bonus Features](#bonus-features)
  - [1. Document Ingestion Pipeline](#1-document-ingestion-pipeline)
  - [2. Advanced Retrieval & Context Optimization](#2-advanced-retrieval--context-optimization)
  - [3. LangGraph Agentic Workflow](#3-langgraph-agentic-workflow)
  - [4. Enterprise API & UI](#4-enterprise-api--ui)
- [End-to-End Workflow](#end-to-end-workflow)
- [Supported Documents](#supported-documents)
- [Repository Structure](#repository-structure)
- [Requirements](#requirements)
- [Prerequisites](#prerequisites)
- [Environment Configuration](#environment-configuration)
- [Backend Setup](#backend-setup)
- [Frontend Setup](#frontend-setup)
- [Running the Complete Application Locally](#running-the-complete-application-locally)
- [Local Docker Infrastructure](#local-docker-infrastructure)
- [Service Ports](#service-ports)
- [API Documentation](#api-documentation)
- [API Endpoints](#api-endpoints)
- [Evaluation & Benchmarks](#evaluation--benchmarks)
- [Running the Evaluation Suite](#running-the-evaluation-suite)
- [Evaluated Metrics](#evaluated-metrics)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)
- [Future Improvements](#future-improvements)
- [Conclusion](#conclusion)

---

# Project Overview

Traditional RAG systems generally follow a simple pipeline:

```text
User Query
   ↓
Retriever
   ↓
Retrieved Documents
   ↓
LLM
   ↓
Answer
```

Although this architecture works for many use cases, it can fail when:

- The user's question is ambiguous.
- The query does not match document wording.
- Retrieved chunks are irrelevant.
- Important information is spread across multiple chunks.
- The retrieved context is insufficient.
- The LLM generates information that is not supported by the source.
- Citations do not accurately correspond to the generated answer.

This project addresses these problems through an **agentic Corrective RAG (CRAG)** architecture powered by **LangGraph**.

Instead of blindly generating an answer from the first retrieval result, the system evaluates retrieval quality, rewrites poor queries, retrieves again, verifies the generated response, and produces structured citations.

The high-level workflow is:

```text
User Question
      ↓
Query / Intent Analyzer
      ↓
 ┌───────────────┬────────────────┐
 │ Document Query│ General Query  │
 └───────┬───────┴───────┬────────┘
         ↓               ↓
 Hybrid Retrieval     Direct LLM
         ↓
 Relevance Grader
         ↓
 ┌───────┴─────────┐
 │                 │
Relevant       Irrelevant
 │                 │
 ↓                 ↓
Answer          Query Rewriter
Generator           ↓
 │              Retry Retrieval
 ↓
Faithfulness Verifier
 ↓
Citation Checker
 ↓
Final Answer
```

---

# Key Highlights

- **Corrective RAG (CRAG)** with automatic retrieval correction.
- **LangGraph-based agentic workflow**.
- Autonomous **intent routing** between document-specific and general queries.
- **Hybrid retrieval** combining dense semantic retrieval and sparse keyword retrieval.
- **BM25 + Reciprocal Rank Fusion (RRF)** for candidate fusion.
- **Neural cross-encoder re-ranking** for improved top-k precision.
- **LLM-based relevance grading**.
- **Automatic query rewriting** for poorly retrieved questions.
- **Faithfulness / hallucination verification**.
- **Structured citations** containing document and page references.
- PDF, TXT, and DOCX ingestion.
- Persistent **Qdrant** vector storage.
- **PostgreSQL** for document metadata and sessions.
- **SQLite fallback** for simpler local environments.
- **Redis** for caching and state-related persistence.
- FastAPI backend with validation and OpenAPI documentation.
- Server-Sent Events (**SSE**) streaming.
- Next.js frontend with document processing status and chat sessions.
- Dedicated evaluation dataset and RAG evaluation suite.
- Docker Compose support for the complete architecture.

---

# Technology Stack

| Layer | Technology |
|---|---|
| LLM | Google Gemini |
| LLM Access | Google AI Studio API |
| LLM Model | `gemini-2.0-flash` |
| Agent Framework | LangGraph |
| LLM / RAG Framework | LangChain |
| Backend | FastAPI |
| Backend Language | Python 3.11+ |
| Frontend | Next.js / React |
| Vector Database | Qdrant |
| Primary Database | PostgreSQL |
| Local Database Fallback | SQLite |
| Cache / State | Redis |
| Embeddings | Local BAAI/bge-small-en-v1.5 model |
| Embedding Model | `BAAI/bge-small-en-v1.5` |
| Embedding Dimension | 384 |
| Sparse Retrieval | BM25 |
| Ranking Fusion | Reciprocal Rank Fusion (RRF) |
| Re-ranking | Cross-Encoder |
| Cross-Encoder Model | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| API Documentation | OpenAPI / Swagger |
| Streaming | Server-Sent Events (SSE) |
| Containerization | Docker / Docker Compose |

---

# System Architecture

The complete system consists of the following major components:

```text
                         ┌──────────────────────┐
                         │     Next.js UI       │
                         │  Chat + Documents    │
                         └──────────┬───────────┘
                                    │
                                    │ HTTP / SSE
                                    ↓
                         ┌──────────────────────┐
                         │     FastAPI API      │
                         └──────────┬───────────┘
                                    │
                                    ↓
                         ┌──────────────────────┐
                         │  LangGraph Workflow  │
                         │                      │
                         │ Intent Analyzer      │
                         │ Retriever            │
                         │ Relevance Grader     │
                         │ Query Rewriter       │
                         │ Answer Generator     │
                         │ Faithfulness Verifier│
                         │ Citation Checker     │
                         └───────┬───────┬──────┘
                                 │       │
                    ┌────────────┘       └────────────┐
                    ↓                                 ↓
          ┌──────────────────┐              ┌─────────────────┐
          │ Qdrant           │              │ Google Gemini   │
          │ Vector Database  │              │ LLM             │
          └──────────────────┘              └─────────────────┘
                    │
                    ↓
          ┌──────────────────┐
          │ PostgreSQL       │
          │ Metadata/Session │
          └──────────────────┘

                    ┌──────────────────┐
                    │ Redis            │
                    │ Cache / State    │
                    └──────────────────┘
```

---

# Agentic Execution Graph

The LangGraph workflow is designed as a self-correcting execution graph.

```mermaid
flowchart TD
    Start([START]) --> Analyzer[1. Query Analyzer]

    Analyzer -->|Document Query| Retriever[2. Hybrid Retriever]
    Analyzer -->|General Query| DirectLLM[Direct LLM Synthesis]

    Retriever --> Grader[3. Relevance Grader]

    Grader -->|Relevant| Generator[5. Answer Generator]
    Grader -->|Irrelevant / Poor| Rewriter[4. Query Rewriter]

    Rewriter -->|Retry Query| Retriever

    Generator --> Verifier[6. Hallucination Verifier]
    Verifier --> Citations[7. Citation Checker]

    Citations --> End([END])
    DirectLLM --> End
```

## Graph Nodes

### 1. Query Analyzer

Determines whether the incoming question requires information from the indexed documents or can be answered as a general conversational question.

```text
User Query
    ↓
Intent Analysis
    ↓
Document Query OR General Query
```

### 2. Hybrid Retriever

For document-related questions, the system retrieves candidate chunks using multiple retrieval strategies:

```text
Dense Semantic Search
        +
Sparse BM25 Search
        ↓
Reciprocal Rank Fusion
        ↓
Candidate Documents
```

### 3. Relevance Grader

The retrieved context is evaluated to determine whether it is relevant and sufficient for answering the user's question.

```text
Retrieved Context
       ↓
LLM Relevance Grading
       ↓
Relevant / Poor
```

### 4. Query Rewriter

If the retrieved context is poor, the system does not immediately generate an answer.

Instead, the query is rewritten to improve retrieval.

```text
Original Query
      ↓
Retrieval Failure
      ↓
Query Rewriter
      ↓
Improved Query
      ↓
Hybrid Retrieval
```

The retry process is bounded using a retry counter to avoid infinite loops.

### 5. Answer Generator

Once relevant context has been identified, the system generates an answer grounded in the retrieved document chunks.

### 6. Hallucination / Faithfulness Verifier

The generated answer is checked against the retrieved source context.

The objective is to ensure that claims in the answer are supported by the available evidence.

### 7. Citation Checker

The final response is checked for source provenance and structured document references.

Example citation format:

```text
[architecture.pdf - Page 4]
```

---

# Core Features

## 1. Document Ingestion Pipeline

The ingestion pipeline converts raw documents into searchable, embedded chunks.

### Multi-Format Support

The application supports:

- PDF
- TXT
- DOCX

The system performs automatic file-type detection and applies the appropriate document loader.

### Data Preprocessing & Cleaning

Before chunking, document content is cleaned and normalized.

Processing includes:

- Removing unnecessary whitespace.
- Eliminating empty pages.
- Handling corrupt or empty text.
- Unicode normalization.
- Standardizing metadata.
- Preserving document/page provenance where available.

> **Important:** Scanned/image-only PDFs may contain no extractable text. Such documents require OCR support or conversion into a text-based PDF/DOCX/TXT before normal text extraction can work.

### Recursive Chunking

Documents are split using recursive chunking.

Default configuration:

```text
Chunk Size:       500
Chunk Overlap:     50
```

The overlap helps preserve semantic continuity between neighboring chunks.

### Embedding Pipeline

The project uses the following **local embedding model**:

```text
BAAI/bge-small-en-v1.5
```

The model is obtained from the Hugging Face model ecosystem and runs locally inside the application. **Hugging Face model ecosystem is not used for deployment.**

Embedding dimension:

```text
384
```

The embedding model runs locally, which avoids per-request embedding API costs. This is an embedding model dependency, not a Hugging Face model ecosystem deployment.

### Persistent Vector Store

Generated embeddings and document chunks are persisted in Qdrant.

This allows indexed documents to remain available across application restarts.

---

# 2. Advanced Retrieval & Context Optimization

## Hybrid Retrieval

The retrieval layer combines:

1. Dense semantic vector search.
2. Sparse BM25 keyword search.

This provides complementary retrieval behavior.

### Dense Retrieval

Dense retrieval captures semantic similarity.

For example:

```text
Question:
"What algorithm is used to rank retrieved documents?"

Document:
"The system uses a neural cross-encoder to reorder candidate passages."

```

Even when exact keywords differ, semantic retrieval can identify the relevant chunk.

### Sparse Retrieval with BM25

BM25 is useful for exact terms, names, identifiers, technical terminology, and keyword-heavy questions.

### Reciprocal Rank Fusion (RRF)

Dense and sparse results are combined using Reciprocal Rank Fusion.

Conceptually:

```text
Dense Results
      +
BM25 Results
      ↓
    RRF
      ↓
Unified Candidate Ranking
```

This reduces dependency on a single retrieval strategy.

---

## Neural Re-ranking

After initial retrieval, candidate chunks are re-ranked using:

```text
cross-encoder/ms-marco-MiniLM-L-6-v2
```

The cross-encoder evaluates the relationship between:

```text
Query + Candidate Chunk
```

and assigns a relevance score.

This allows the system to improve top-k precision after the broader retrieval stage.

---

## Context Filtering & Truncation

Before sending context to the LLM, the system:

- Removes duplicate content.
- Filters low-confidence chunks.
- Applies similarity/relevance thresholds.
- Controls context size.
- Keeps the most useful chunks.

Default similarity threshold:

```text
0.7
```

---

## Structured Citations

The system maintains provenance between:

```text
Answer
  ↓
Retrieved Chunk
  ↓
Document
  ↓
Page
```

Example:

```text
[architecture.pdf - Page 4]
```

This makes generated answers easier to verify.

---

# 3. LangGraph Agentic Workflow

The system uses a structured `GraphState` to maintain workflow information.

Important state fields include:

```text
question
rewritten_query
documents
relevance_score
answer
citations
retry_count
```

The state allows each node to access the information generated by previous nodes.

## Intent Analyzer

Classifies queries into:

```text
Document-specific
        OR
General conversational
```

Document questions are routed through retrieval.

General questions can be routed directly to the LLM.

## Relevance Grader

The relevance grader evaluates whether retrieved context is sufficient.

If the context is relevant:

```text
Retriever → Grader → Generator
```

If the context is poor:

```text
Retriever → Grader → Query Rewriter → Retriever
```

## Self-Corrective Query Rewriting

The query rewriter reformulates vague, incomplete, or poorly performing queries.

The retry count is bounded to prevent an infinite retrieval loop.

## Faithfulness Verification

The generated response is checked against the retrieved context.

The objective is to minimize unsupported claims and hallucinations.

## Citation Checking

The final answer is validated for citation correctness and source provenance.

---

# 4. Enterprise API & UI

## FastAPI Backend

The backend provides:

- Asynchronous API endpoints.
- Pydantic request/response validation.
- Structured application logging.
- CORS middleware.
- OpenAPI documentation.
- Document management APIs.
- Chat APIs.
- Session history.
- Health checks.
- Streaming responses.

## Server-Sent Events (SSE)

The application provides real-time response streaming through:

```text
POST /api/v1/chat/stream
```

This allows the frontend to receive generated output progressively.

## Next.js Frontend

The frontend provides a modern interface for:

- Document uploading.
- Document processing status.
- Indexed document management.
- Chat sessions.
- Streaming answers.
- Citation badges.
- Expandable source references.

Document status follows the conceptual workflow:

```text
Upload
  ↓
Processing
  ↓
Indexed
```

---


# Bonus Features

The implementation goes beyond a basic RAG pipeline and includes the following bonus capabilities:

## 1. Corrective RAG (CRAG)

The system evaluates retrieval quality and automatically corrects poor retrieval instead of blindly generating an answer from the first result.

```text
Question
   ↓
Analyze
   ↓
Retrieve
   ↓
Grade
   ├── Good → Answer
   │
   └── Bad → Rewrite → Retrieve Again
```

## 2. Agentic LangGraph Workflow

The question-answering process is represented as a stateful LangGraph workflow with dedicated nodes for analysis, retrieval, grading, rewriting, generation, verification, and citation checking.

## 3. Hybrid Retrieval

The retrieval layer combines:

- Dense semantic retrieval
- Sparse BM25 keyword retrieval
- Reciprocal Rank Fusion (RRF)

This improves retrieval for both semantic and exact-keyword queries.

## 4. Cross-Encoder Re-ranking

Retrieved candidates are re-ranked using `cross-encoder/ms-marco-MiniLM-L-6-v2` to improve top-k relevance before answer generation.

## 5. Automatic Query Rewriting

When the relevance grader identifies weak retrieval, the original query is rewritten and sent through retrieval again. The retry process is bounded to prevent infinite loops.

## 6. Faithfulness / Hallucination Verification

Generated answers are checked against the retrieved evidence to reduce unsupported claims and hallucinations.

## 7. Citation Verification

The system validates source provenance and produces structured document/page citations such as:

```text
[architecture.pdf - Page 4]
```

## 8. Multi-Format Document Ingestion

The system supports:

- PDF
- TXT
- DOCX

with document-type detection, text cleaning, metadata normalization, recursive chunking, and persistent indexing.

## 9. Context Optimization

Before generation, the system can remove duplicate content, filter low-confidence chunks, apply relevance thresholds, control context size, and retain the most useful evidence.

## 10. Streaming Responses

The application supports Server-Sent Events (SSE) so generated responses can be streamed progressively to the frontend.

## 11. Persistent Document and Session Storage

The architecture supports Qdrant for vector persistence, PostgreSQL for metadata/session storage, SQLite as a local fallback, and Redis for caching/state-related persistence.

## 12. Structured RAG Evaluation

The project includes a dedicated evaluation dataset and evaluation pipeline covering factual, multi-hop, citation, no-answer, ambiguous, and hallucination-oriented cases, with metrics including Recall@K, Precision@K, Faithfulness, Answer Relevance, and Citation Correctness.

# End-to-End Workflow

## Document Upload Flow

```text
User Uploads PDF / TXT / DOCX
            ↓
FastAPI Upload Endpoint
            ↓
File-Type Detection
            ↓
Document Loading
            ↓
Text Cleaning
            ↓
Metadata Normalization
            ↓
Recursive Chunking
            ↓
Embedding Generation
            ↓
Qdrant Vector Storage
            ↓
Metadata / Session Storage
            ↓
Document Indexed
```

## Question Answering Flow

```text
User Question
      ↓
Intent Analyzer
      ↓
 ┌────┴─────┐
 ↓          ↓
Document   General
Query      Query
 ↓          ↓
Hybrid     Direct
Retrieval  LLM
 ↓
Relevance Grader
 ↓
 ┌────┴─────┐
 ↓          ↓
Good       Poor
 ↓          ↓
Generator  Query Rewriter
 ↓          ↓
Verifier   Retrieval Retry
 ↓
Citation Checker
 ↓
Final Answer
```

---

# Supported Documents

| Format | Supported |
|---|---|
| PDF | Yes |
| TXT | Yes |
| DOCX | Yes |

## Scanned PDF Note

A scanned PDF may contain images rather than machine-readable text.

In that situation, standard PDF text extraction may return:

```text
No extractable text
```

The project can be configured to use OCR through the Google API integration for scanned pages, or users can provide a text-based PDF/DOCX/TXT file.

---

# Repository Structure

```text
RAG/
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI route definitions (v1)
│   │   ├── core/                # App configurations & settings
│   │   ├── graph/               # LangGraph state, nodes, edges & workflows
│   │   ├── models/              # Pydantic schemas & DB models
│   │   ├── rag/                 # Ingestion, loaders, chunking, reranking & Qdrant
│   │   └── services/            # Business logic & LLM connectors
│   ├── main.py                  # Application entrypoint
│   └── requirements.txt         # Python dependencies
│
├── frontend/
│   ├── app/                     # Next.js App Router
│   ├── components/              # Chat, document upload & citation UI
│   ├── public/                  # Static assets
│   └── package.json             # Node.js dependencies
│
├── data/                        # Local persistence (Qdrant / SQLite)
├── evaluation/                  # Test datasets, evaluation scripts & benchmarks
│
├── docker-compose.yml           # Production multi-container composition
├── Dockerfile                   # Root full-stack container definition
├── Dockerfile.backend           # Backend container definition
├── Dockerfile.frontend          # Frontend container definition
├── .env.example                 # Environment variable template
├── Architecture_Image.png       # System architecture diagram
└── README.md                    # Project documentation
```

---

# Requirements

The project requires the Python dependencies defined in:

```text
RAG/backend/requirements.txt
```

The frontend dependencies are defined in:

```text
RAG/frontend/package.json
```

## Python Requirements

Python:

```text
Python 3.11+
```

## Node.js Requirements

Node.js:

```text
Node.js 18+
```

npm is required for installing frontend packages.

## External Services

Depending on the configuration, the project uses:

- Google AI Studio / Gemini API.
- Qdrant.
- PostgreSQL.
- Redis.

These can be started locally or through Docker Compose.

---

# Prerequisites

Install the following before starting the project:

1. Python 3.11 or newer.
2. Node.js 18 or newer.
3. npm.
4. Git.
5. Docker Desktop (optional if running services through Docker).
6. Google AI Studio API key.

Verify installations:

```bash
python --version
```

```bash
node --version
```

```bash
npm --version
```

```bash
git --version
```

---

# Environment Configuration

Create a `.env` file in the project root.

The project provides:

```text
.env.example
```

Copy the example configuration to:

```text
.env
```

Example configuration:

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

## Environment Variable Reference

| Variable | Description | Example |
|---|---|---|
| `GOOGLE_API_KEY` | Google AI Studio API key | `your_key` |
| `LLM_PROVIDER` | LLM provider | `google` |
| `LLM_MODEL` | Gemini model | `gemini-2.0-flash` |
| `EMBEDDING_PROVIDER` | Embedding execution mode | `local` |
| `LOCAL_EMBEDDING_MODEL` | Local embedding model | `BAAI/bge-small-en-v1.5` |
| `EMBEDDING_DIM` | Embedding vector dimension | `384` |
| `RETRIEVAL_TOP_K` | Number of retrieval results | `5` |
| `SIMILARITY_SCORE_THRESHOLD` | Minimum similarity threshold | `0.7` |
| `USE_SQLITE_FALLBACK` | Enables SQLite fallback for local environments | `true` |
| `USE_LOCAL_QDRANT_STORAGE` | Enables local Qdrant persistence | `true` |
| `DATABASE_URL` | PostgreSQL database URL | `postgresql://...` |
| `ASYNC_DATABASE_URL` | Async PostgreSQL URL | `postgresql+asyncpg://...` |
| `REDIS_URL` | Redis connection URL | `redis://localhost:6379/0` |
| `CHUNK_SIZE` | Chunk size | `500` |
| `CHUNK_OVERLAP` | Chunk overlap | `50` |

## Google API Key

Set:

```env
GOOGLE_API_KEY=your_google_ai_studio_api_key_here
```

Do not commit the real API key to Git.

Keep `.env` private and commit only `.env.example`.

---

# Backend Setup

The backend is located at:

```text
RAG/backend/
```

## Step 1: Open Terminal

Navigate to the project:

```bash
cd RAG
```

Then enter the backend directory:

```bash
cd backend
```

## Step 2: Create Virtual Environment

Create a Python virtual environment:

```bash
python -m venv .venv
```

## Step 3: Activate Virtual Environment

### Windows

For Command Prompt:

```cmd
.venv\Scripts\activate
```

For PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

After activation, the terminal should show something similar to:

```text
(.venv)
```

### Linux / macOS

```bash
source .venv/bin/activate
```

---

# Installing `requirements.txt`

The backend dependency file is located at:

```text
RAG/backend/requirements.txt
```

This file contains the Python packages required by the backend.

After activating the virtual environment, make sure you are inside:

```text
RAG/backend/
```

Then run:

```bash
pip install -r requirements.txt
```

Alternatively, from the project root you can run:

```bash
pip install -r backend/requirements.txt
```

## Recommended Installation Sequence

```bash
cd RAG
cd backend
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Then:

```bash
python -m pip install --upgrade pip
```

Then install all project dependencies:

```bash
pip install -r requirements.txt
```

Verify installed packages:

```bash
pip list
```

If the installation completes successfully, the backend environment is ready.

---

# Start the Backend

From the appropriate project directory, start FastAPI using Uvicorn.

If the project structure/package imports expect the command shown in the original setup:

```bash
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

If you are already inside `RAG/backend`, use the import path that matches your actual package layout. For a `main.py` directly inside the backend directory, the commonly appropriate command is:

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The exact command depends on whether `backend` is being treated as a Python package from the project root or whether `main.py` is executed from inside `backend`.

Backend URL:

```text
http://127.0.0.1:8000
```

---

# Backend Health Check

Open:

```text
http://127.0.0.1:8000/api/v1/health
```

Expected behavior is a successful health response from the backend.

Chat subsystem health:

```text
http://127.0.0.1:8000/api/v1/health/chat
```

This endpoint checks the vector engine and LLM-related subsystem status.

---

# Frontend Setup

The frontend is located at:

```text
RAG/frontend/
```

Open a new terminal.

From the project root:

```bash
cd RAG
cd frontend
```

Install Node.js dependencies:

```bash
npm install
```

Start the Next.js development server:

```bash
npm run dev
```

Frontend URL:

```text
http://localhost:3000
```

---

# Running the Complete Application Locally

For a local development setup, use separate terminals.

## Terminal 1 — Backend

```bash
cd RAG/backend
```

Activate the environment:

```powershell
.venv\Scripts\Activate.ps1
```

Start FastAPI:

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Use the project-root `backend.main:app` form instead if your package/import structure requires it.

## Terminal 2 — Frontend

```bash
cd RAG/frontend
npm install
npm run dev
```

## Terminal 3 — Infrastructure

If PostgreSQL, Redis, and Qdrant are not being run locally as native services, start them using Docker Compose:

```bash
cd RAG
docker compose up -d postgres redis qdrant
```

If the service names differ in the actual `docker-compose.yml`, use the service names defined there.

## Access the Application

Frontend:

```text
http://localhost:3000
```

Swagger:

```text
http://localhost:8000/docs
```

### Backend Health Check

You can verify that the backend is running by opening the following endpoint in your browser:

```text
http://127.0.0.1:8000/api/v1/health
```

Or, check the backend health from the terminal using:

```text
curl http://127.0.0.1:8000/api/v1/health
```

Vector Engine (Qdrant for Knowledge Base): 

```text
http://localhost:6333/dashboard
```



---

# Local Docker Infrastructure

The project includes Docker support for running the required infrastructure locally.

Docker Compose can initialize the local services:

- PostgreSQL
- Redis
- Qdrant
- FastAPI backend
- Next.js frontend

## Start the Local Stack

From the project root:

```bash
docker compose up --build
```

This builds the application containers and starts the configured services.

For background execution:

```bash
docker compose up --build -d
```

## Stop the Stack

```bash
docker compose down
```

## Rebuild Containers

```bash
docker compose up --build
```

## View Logs

```bash
docker compose logs
```

For a specific service:

```bash
docker compose logs backend
```

or:

```bash
docker compose logs frontend
```

The exact service names depend on the project's `docker-compose.yml`.

---

# Docker Services

The architecture is designed around the following services:

| Service | Port | Purpose |
|---|---:|---|
| PostgreSQL | `5432` | Metadata and session database |
| Redis | `6379` | Cache and state |
| Qdrant HTTP | `6333` | Vector database API |
| Qdrant gRPC | `6334` | Qdrant gRPC interface |
| FastAPI | `8000` | Backend API |
| Next.js | `3000` | Frontend |

---

# API Documentation

FastAPI automatically provides interactive OpenAPI documentation.

Swagger UI:

```text
http://localhost:8000/docs
```

Alternative OpenAPI documentation:

```text
http://localhost:8000/redoc
```

The Swagger interface can be used to:

- Inspect endpoints.
- View request schemas.
- View response schemas.
- Upload documents.
- Test API requests.
- Test health endpoints.
- Test chat endpoints.

---

# API Endpoints

## Documents

### Upload Document

```text
POST /api/v1/documents/upload
```

Purpose:

```text
Upload a PDF/TXT/DOCX document and trigger asynchronous ingestion.
```

High-level flow:

```text
Upload
 ↓
Load
 ↓
Clean
 ↓
Chunk
 ↓
Embed
 ↓
Index in Qdrant
```

---

### List Documents

```text
GET /api/v1/documents
```

Purpose:

```text
Retrieve all indexed documents and their metadata.
```

---

### Delete Document

```text
DELETE /api/v1/documents/{id}
```

Purpose:

```text
Delete a document and purge its associated vectors.
```

---

# Chat APIs

## Agentic Chat

```text
POST /api/v1/chat
```

Purpose:

```text
Execute agentic question answering with session tracking.
```

The request is processed through the LangGraph workflow.

---

## Streaming Chat

```text
POST /api/v1/chat/stream
```

Purpose:

```text
Stream generated responses using Server-Sent Events (SSE).
```

This is useful for responsive conversational interfaces.

---

## Chat History

```text
GET /api/v1/chat/history/{session_id}
```

Purpose:

```text
Fetch interaction history for a particular chat session.
```

---

# Health APIs

## Core Health

```text
GET /api/v1/health
```

Checks core application health and database connectivity.

## Chat Health

```text
GET /api/v1/health/chat
```

Checks:

- Vector engine.
- LLM subsystem.

---

# API Summary

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/documents/upload` | POST | Upload and ingest PDF/TXT/DOCX |
| `/api/v1/documents` | GET | Retrieve indexed documents |
| `/api/v1/documents/{id}` | DELETE | Delete document and vectors |
| `/api/v1/chat` | POST | Agentic question answering |
| `/api/v1/chat/stream` | POST | SSE streaming chat |
| `/api/v1/chat/history/{session_id}` | GET | Retrieve chat history |
| `/api/v1/health` | GET | Core health check |
| `/api/v1/health/chat` | GET | Vector/LLM health check |

---

# Evaluation & Benchmarks

The project includes a dedicated evaluation suite to measure the quality of retrieval, answers, citations, and hallucination resistance.

Evaluation files are located under:

```text
evaluation/
```

The custom evaluation dataset contains **30 questions** divided into multiple categories.

## Evaluation Categories

### 1. Direct / Factual Questions

Questions that require a straightforward answer from the indexed documents.

Example:

```text
What technology is used as the vector database?
```

### 2. Multi-Hop Reasoning Questions

Questions requiring information from multiple pieces of context or multiple document sections.

### 3. Citation-Specific Lookups

Questions designed to test whether the system identifies the correct source and page.

### 4. Out-of-Scope / Unanswerable Questions

Questions where the required information does not exist in the indexed documents.

The system should avoid inventing an answer.

### 5. Ambiguous Questions

Questions that are vague or underspecified and may require query correction or better interpretation.

### 6. Adversarial / Hallucination-Inducing Prompts

Prompts designed to test whether the system produces unsupported claims.

---

# Evaluation Dataset

The dataset is located at:

```text
evaluation/dataset.json
```

Evaluation results are generated in:

```text
evaluation/evaluation_results.json
```

and:

```text
evaluation/evaluation_results.md
```

---

# Running the Evaluation Suite

From the project root:

```bash
python evaluation/evaluate_ragas.py
```

If your virtual environment is not activated, activate it first.

### Windows

```powershell
cd RAG/backend
.venv\Scripts\Activate.ps1
cd ..
python evaluation/evaluate_ragas.py
```

### Linux / macOS

```bash
cd RAG/backend
source .venv/bin/activate
cd ..
python evaluation/evaluate_ragas.py
```

The evaluation script should be run against an appropriately configured application and dataset.

---

# Evaluated Metrics

The project evaluates several important RAG quality metrics.

| Metric | Target / Measured Objective | Purpose |
|---|---:|---|
| Recall@K | `> 0.85` | Ensures relevant chunks appear in the candidate set |
| Precision@K | `> 0.80` | Measures chunk relevance after re-ranking |
| Faithfulness | `> 0.90` | Verifies claims are derived from retrieved context |
| Answer Relevance | `> 0.88` | Measures whether the answer addresses the question |
| Citation Correctness | `> 0.95` | Validates source references against used context |

## Recall@K

Measures whether relevant information is present among the retrieved candidates.

High Recall@K means:

```text
Relevant information
        ↓
Likely to be retrieved
```

Target:

```text
Recall@K > 0.85
```

## Precision@K

Measures how many of the retrieved/re-ranked chunks are actually relevant.

Target:

```text
Precision@K > 0.80
```

The cross-encoder re-ranking stage is intended to improve this metric.

## Faithfulness

Measures whether generated claims are supported by the retrieved context.

Target:

```text
Faithfulness > 0.90
```

This is especially important for hallucination reduction.

## Answer Relevance

Measures whether the generated answer actually addresses the user's question.

Target:

```text
Answer Relevance > 0.88
```

## Citation Correctness

Measures whether citations correctly identify the source material used to construct the answer.

Target:

```text
Citation Correctness > 0.95
```

---

# Evaluation Output

After execution, detailed results are expected in:

```text
evaluation/evaluation_results.json
```

A human-readable summary is expected in:

```text
evaluation/evaluation_results.md
```

These files can be used to compare changes to retrieval, prompting, ranking, and generation behavior.

---

# Limitations

Although the architecture is designed for production-grade RAG workflows, several limitations remain.

## 1. Gemini API Rate Limits

The Google Gemini free API tier may have Requests Per Minute (RPM) limitations.

Heavy testing or concurrent usage can therefore cause:

- Rate-limit errors.
- Delayed responses.
- Failed evaluation requests.

For production workloads, appropriate API quotas and infrastructure should be configured.

---

## 2. Model Warmup

The first execution may be slower because local models need to be downloaded and initialized.

The following models may require initial downloads:

```text
BAAI/bge-small-en-v1.5
```

and:

```text
cross-encoder/ms-marco-MiniLM-L-6-v2
```

After initialization, subsequent requests can avoid the initial model download overhead.

---

## 3. Hardware Footprint

Local embedding generation and neural cross-encoder re-ranking require system resources.

Approximately:

```text
8 GB – 16 GB RAM
```

is recommended for comfortable local throughput, depending on workload, batch sizes, concurrency, and the surrounding application stack.

Higher workloads may require more CPU, RAM, and/or GPU resources.

---

## 4. Scanned Documents

Image-only/scanned PDFs may not contain extractable text.

Without OCR:

```text
Scanned PDF
    ↓
Text Extraction
    ↓
No / Insufficient Text
```

Such documents require OCR processing or conversion to a machine-readable format.

---

## 5. Retrieval Is Not Guaranteed to Be Perfect

Even with:

- Dense retrieval.
- BM25.
- RRF.
- Cross-encoder re-ranking.
- Query rewriting.

the system may still fail to retrieve the exact evidence required for an unusual or extremely ambiguous question.

---

## 6. LLM-Based Evaluation

Some evaluation components use LLM-based judgments.

Therefore, evaluation scores may vary depending on:

- Model behavior.
- Prompting.
- Context.
- Dataset.
- API version.
- Sampling behavior.

Metrics should therefore be interpreted as evaluation signals rather than absolute guarantees.

---

# Troubleshooting

## `pip install -r requirements.txt` Fails

First verify Python:

```bash
python --version
```

Confirm that the virtual environment is active:

```text
(.venv)
```

Then upgrade pip:

```bash
python -m pip install --upgrade pip
```

Retry:

```bash
pip install -r RAG/backend/requirements.txt
```

---

## Python Is Not Found on Windows

Verify:

```powershell
python --version
```

If Python is not recognized, install Python 3.11+ and ensure Python is available in PATH.

Then recreate the environment:

```powershell
cd RAG\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## PowerShell Does Not Allow Virtual Environment Activation

If PowerShell blocks the activation script, you may need to adjust the execution policy for your user account according to your system's security policy.

Alternatively, activate the environment through Command Prompt:

```cmd
.venv\Scripts\activate
```

---

## `GOOGLE_API_KEY` Error

Make sure `.env` exists in the expected project root and contains:

```env
GOOGLE_API_KEY=your_google_ai_studio_api_key_here
```

Do not include extra quotes or whitespace unless your configuration loader specifically expects them.

Restart the backend after modifying environment variables.

---

## Scanned PDF Error

If document ingestion reports that a PDF is scanned or contains no extractable text:

1. Use a text-based PDF.
2. Convert the document to DOCX/TXT.
3. Enable/configure OCR support.
4. Provide a Google API key if the project's OCR fallback requires it.
5. Re-upload the document after OCR/text extraction is available.

---

## Qdrant Connection Problems

Verify that Qdrant is running.

With Docker Compose:

```bash
docker compose ps
```

Check Qdrant logs:

```bash
docker compose logs qdrant
```

The default Qdrant ports are:

```text
6333
6334
```

---

## PostgreSQL Connection Problems

Verify PostgreSQL:

```bash
docker compose ps
```

Check:

```bash
docker compose logs postgres
```

Confirm the database URL matches your environment configuration:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/rag_db
```

---

## Redis Connection Problems

Verify Redis:

```bash
docker compose ps
```

Check:

```bash
docker compose logs redis
```

Default configuration:

```env
REDIS_URL=redis://localhost:6379/0
```

---

## Frontend Cannot Reach Backend

Verify that FastAPI is running:

```text
http://127.0.0.1:8000/api/v1/health
```

Then verify the frontend configuration points to the correct backend URL.

Also check:

- CORS configuration.
- Backend port.
- Frontend environment variables.
- Browser developer console.
- FastAPI logs.

---

# Future Improvements

Potential extensions include:

- OCR pipeline for scanned PDFs.
- Multi-vector retrieval.
- Parent-document retrieval.
- Contextual compression.
- Query decomposition.
- More advanced multi-hop retrieval.
- Metadata-aware filtering.
- Hybrid search tuning.
- Adaptive retrieval depth.
- Streaming citations.
- User authentication.
- Role-based access control.
- Document-level permissions.
- Background task queues.
- Distributed ingestion workers.
- GPU acceleration for embeddings/re-ranking.
- Automated evaluation in CI/CD.
- RAG regression testing.
- Better observability and tracing.
- Human feedback loops.
- Conversation-aware query rewriting.
- Per-document access control.
- Production-grade object storage for uploaded documents.

---

# Development Workflow

A typical development workflow is:

```text
1. Start infrastructure
        ↓
2. Start backend
        ↓
3. Start frontend
        ↓
4. Upload documents
        ↓
5. Wait for indexing
        ↓
6. Ask document questions
        ↓
7. Inspect citations
        ↓
8. Run evaluation
        ↓
9. Analyze metrics
        ↓
10. Improve retrieval / prompts / ranking
```

---

# Quick Start

For experienced users, the complete local workflow is:

## 1. Clone / Open the Project

```bash
cd RAG
```

## 2. Configure Environment

Create:

```text
.env
```

and configure:

```env
GOOGLE_API_KEY=your_google_ai_studio_api_key_here
```

## 3. Create Backend Environment

```bash
cd backend
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
```

## 4. Install Backend Dependencies

```bash
pip install -r requirements.txt
```

The dependency file is:

```text
RAG/backend/requirements.txt
```

## 5. Start Backend

From a package-aware project-root setup:

```bash
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Or, if running from inside `RAG/backend` with `main.py` directly importable:

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

## 6. Start Frontend

Open another terminal:

```bash
cd RAG/frontend
npm install
npm run dev
```

## 7. Start Infrastructure

If using Docker for PostgreSQL, Redis, and Qdrant:

```bash
cd RAG
docker compose up -d postgres redis qdrant
```

## 8. Open the Application

Frontend:

```text
http://localhost:3000
```

Backend:

```text
http://127.0.0.1:8000
```

Swagger:

```text
http://localhost:8000/docs
```

---

# Full Docker Quick Start

If you want the entire architecture through Docker:

```bash
cd RAG
```

Configure `.env`, then:

```bash
docker compose up --build
```

Open:

```text
Frontend: http://localhost:3000
Backend:  http://localhost:8000
Swagger:  http://localhost:8000/docs
```

To stop:

```bash
docker compose down
```

---

# Project Goals

The primary goals of this project are:

1. Improve retrieval quality compared with basic RAG.
2. Correct poor retrieval automatically.
3. Reduce hallucinated answers.
4. Provide source-grounded responses.
5. Provide verifiable document/page citations.
6. Support complex document question answering.
7. Provide a scalable API and frontend architecture.
8. Enable measurable RAG evaluation.
9. Maintain persistent document indexes.
10. Demonstrate production-oriented agentic RAG design.

---

# Why Corrective RAG?

A conventional RAG system may behave like:

```text
Query
 ↓
Retrieve
 ↓
Generate
```

If retrieval is wrong, generation can also be wrong.

Corrective RAG introduces an additional decision loop:

```text
Query
 ↓
Retrieve
 ↓
Grade
 ↓
Is context relevant?
 ├── YES → Generate
 └── NO  → Rewrite Query
                ↓
             Retrieve Again
```

This allows the system to recover from poor initial retrieval instead of blindly trusting the first result.

---

# Why Hybrid Retrieval?

Different retrieval methods solve different problems.

```text
Dense Retrieval
→ Semantic similarity

BM25
→ Exact keyword matching

RRF
→ Combines rankings

Cross-Encoder
→ Fine-grained relevance scoring
```

Together, they provide a stronger retrieval pipeline than relying on a single retrieval strategy.

---

# Why Verification?

Even when the correct chunks are retrieved, an LLM can potentially:

- Add unsupported information.
- Misinterpret evidence.
- Combine facts incorrectly.
- Produce an inaccurate citation.

Therefore, the final pipeline includes:

```text
Answer
 ↓
Faithfulness Verification
 ↓
Citation Verification
 ↓
Final Response
```

This architecture is specifically designed to make document QA more trustworthy and auditable.

---

# Summary

This project implements a complete **Advanced RAG + Agentic Document QA system** using a self-correcting CRAG architecture.

The system combines:

```text
Document Ingestion
       +
Recursive Chunking
       +
Local Embeddings
       +
Dense Retrieval
       +
BM25
       +
RRF
       +
Cross-Encoder Re-ranking
       +
LangGraph Agent Workflow
       +
Relevance Grading
       +
Query Rewriting
       +
LLM Generation
       +
Faithfulness Verification
       +
Citation Checking
       +
FastAPI
       +
Next.js
       +
Qdrant
       +
PostgreSQL
       +
Redis
```

The resulting architecture is intended to provide a robust foundation for **document-grounded, self-correcting, citation-aware question answering**.

---

# License

Add the appropriate license for your project here.

Example:

```text
MIT License
```

If this repository is private or proprietary, replace this section with the applicable project ownership and usage terms.

---

# Author / Project Information

**Project:** Enterprise Corrective RAG (CRAG) System

**Architecture:** Corrective RAG (CRAG) + Agentic LangGraph Workflow

**Backend:** FastAPI + LangChain + LangGraph

**Frontend:** Next.js

**Vector Store:** Qdrant

**Database:** PostgreSQL / SQLite fallback

**Cache & State:** Redis

**LLM:** Google Gemini via Google AI Studio

**Embeddings:** local `BAAI/bge-small-en-v1.5` model

**Re-ranking:** `cross-encoder/ms-marco-MiniLM-L-6-v2`
