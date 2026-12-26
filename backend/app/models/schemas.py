from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


# Document Schemas
class DocumentStatusEnum(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    INDEXED = "INDEXED"
    FAILED = "FAILED"


class ChunkResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    content: str
    tokens_count: int
    vector_id: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentResponse(BaseModel):
    id: str
    filename: str
    file_type: str
    file_size: int
    status: DocumentStatusEnum
    total_chunks: int
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentDetailResponse(DocumentResponse):
    chunks: List[ChunkResponse] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    total: int
    documents: List[DocumentResponse]


# Chat & Citation Schemas
class Citation(BaseModel):
    id: str
    document_id: str
    document_name: str
    chunk_index: int
    page: Optional[int] = None
    text_snippet: str
    score: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class NodeExecutionStep(BaseModel):
    node_name: str
    status: str  # "started", "completed", "failed", "skipped"
    duration_ms: Optional[float] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User prompt or question")
    session_id: Optional[str] = Field(None, description="Chat session ID. If not provided, a new session is created.")
    document_ids: Optional[List[str]] = Field(default=None, description="Optional filter by document IDs")


class ChatMessageResponse(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    citations: List[Citation] = Field(default_factory=list)
    node_steps: List[NodeExecutionStep] = Field(default_factory=list)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatSessionResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class ChatStreamEvent(str, Enum):
    NODE_UPDATE = "node_update"
    TOKEN = "token"
    CITATION = "citation"
    VERIFICATION = "verification"
    DONE = "done"
    ERROR = "error"


class ChatStreamChunk(BaseModel):
    event: ChatStreamEvent
    data: Dict[str, Any]


# CRAG Structured Evaluation Schemas
class IntentClassification(BaseModel):
    intent: str = Field(
        ...,
        description="Query intent: 'RAG_SEARCH' (requires document knowledge), 'DIRECT_CHAT' (greeting, chitchat, coding/general questions not needing documents), 'SUMMARY' (summarize uploaded documents), 'AMBIGUOUS' (needs clarification)"
    )
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field(..., description="Explanation for chosen intent")


class DocumentRelevanceGrade(BaseModel):
    chunk_id: str
    is_relevant: bool = Field(..., description="True if the chunk directly helps answer the query")
    relevance_score: float = Field(..., ge=0.0, le=1.0, description="Semantic relevance score from 0 to 1")
    key_points: List[str] = Field(default_factory=list, description="Key extracted facts or concepts")
    reasoning: str = Field(..., description="Reason for the relevance score")


class GraderBatchResult(BaseModel):
    grades: List[DocumentRelevanceGrade]
    overall_quality: str = Field(
        ...,
        description="'ADEQUATE' (can answer confidently), 'PARTIAL' (some information present), 'INSUFFICIENT' (requires query rewriting)"
    )
    suggested_rewrite_focus: Optional[str] = Field(None, description="Suggestions for query rewrite if insufficient")


class QueryRewriteOutput(BaseModel):
    rewritten_query: str = Field(..., description="Improved, context-rich search query optimized for vector & BM25 retrieval")
    search_terms: List[str] = Field(default_factory=list, description="Extracted keywords and synonyms for BM25 hybrid search")
    rationale: str = Field(..., description="Why the query was reformulated")


class VerificationResult(BaseModel):
    is_grounded: bool = Field(..., description="True if the generated answer is completely grounded in retrieved documents")
    hallucination_score: float = Field(..., ge=0.0, le=1.0, description="0.0 = completely faithful, 1.0 = completely hallucinated")
    faithfulness_score: float = Field(..., ge=0.0, le=1.0, description="1.0 = completely faithful, 0.0 = unsupported claims")
    unsupported_claims: List[str] = Field(default_factory=list, description="Any claims in the answer not supported by retrieved context")
    corrected_answer: Optional[str] = Field(None, description="Corrected answer if minor hallucinations were detected")
    reasoning: str = Field(..., description="Detailed verification analysis")


# System Health
class ServiceStatus(BaseModel):
    status: str
    latency_ms: Optional[float] = None
    details: Optional[Dict[str, Any]] = None


class HealthCheckResponse(BaseModel):
    status: str
    timestamp: datetime
    version: str = "1.0.0"
    services: Dict[str, ServiceStatus]


# Backwards-compatible aliases used by API routes
class ChatResponse(ChatMessageResponse):
    """Backward-compatible response model for single chat messages."""
    pass


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: List[Dict[str, Any]] = Field(default_factory=list)


# ==========================================
# ATS PORTAL SCHEMAS
# ==========================================

class ParsedResumeSchema(BaseModel):
    candidate_name: str = Field(default="Unknown Candidate")
    email: Optional[str] = None
    phone: Optional[str] = None
    summary: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    total_experience_years: float = Field(default=0.0)
    experience: List[Dict[str, Any]] = Field(default_factory=list)
    education: List[Dict[str, Any]] = Field(default_factory=list)
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)


class FormattingAuditSchema(BaseModel):
    is_ats_readable: bool = True
    detected_sections: List[str] = Field(default_factory=list)
    missing_sections: List[str] = Field(default_factory=list)
    quantified_bullets_count: int = 0
    total_bullets_count: int = 0
    warnings: List[str] = Field(default_factory=list)


class JobCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    department: Optional[str] = None
    location: str = "Remote"
    experience_required_years: float = Field(default=0.0, ge=0)
    description: str = Field(..., min_length=20)
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)


class JobResponse(BaseModel):
    id: str
    title: str
    department: Optional[str] = None
    location: str
    experience_required_years: float
    description: str
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ScoreBreakdown(BaseModel):
    overall_ats_score: float
    semantic_experience_score: float
    keyword_skill_score: float
    impact_metrics_score: float
    formatting_structure_score: float



class BulletAuditItem(BaseModel):
    bullet: str
    severity: str  # "weak_bullet" | "minor_polish"
    reason: str
    weak_words: List[str] = []


class ATSEvaluationResponse(BaseModel):
    evaluation_id: str
    job_id: str
    resume_id: str
    candidate_name: str
    job_title: str
    scores: ScoreBreakdown
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    formatting_audit: FormattingAuditSchema
    evidence_citations: List[Dict[str, Any]] = Field(default_factory=list)
    ai_gap_analysis: str
    improvement_suggestions: List[str]
    bullet_audit: List[BulletAuditItem] = Field(default_factory=list)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BulletRewriteRequest(BaseModel):
    resume_id: str
    job_id: str
    original_bullet: str = Field(..., min_length=5)


class BulletRewriteResponse(BaseModel):
    original_bullet: str
    rewritten_bullet: str
    added_keywords: List[str] = Field(default_factory=list)
    rationale: str


class CandidateSearchRequest(BaseModel):
    query: str = Field(..., min_length=3)
    job_id: Optional[str] = None
    min_score: float = Field(default=0.0, ge=0, le=100)
    top_k: int = Field(default=5, ge=1, le=20)