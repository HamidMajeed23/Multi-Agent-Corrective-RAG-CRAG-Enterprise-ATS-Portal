import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    Enum as SQLEnum,
    JSON,
)
from sqlalchemy.orm import relationship
import enum
from backend.app.core.database import Base


class DocumentStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    INDEXED = "INDEXED"
    FAILED = "FAILED"


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    filename = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_size = Column(Integer, nullable=False)  # in bytes
    status = Column(
        SQLEnum(DocumentStatus, name="document_status"),
        default=DocumentStatus.PENDING,
        nullable=False,
        index=True
    )
    total_chunks = Column(Integer, default=0, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan", lazy="selectin")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    tokens_count = Column(Integer, default=0, nullable=False)
    vector_id = Column(String(64), nullable=True, index=True)
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", back_populates="chunks")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), default="New Conversation", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at", lazy="selectin")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(SQLEnum(MessageRole, name="message_role"), nullable=False)
    content = Column(Text, nullable=False)
    citations_json = Column(JSON, default=list, nullable=False)
    node_steps_json = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    session = relationship("ChatSession", back_populates="messages")


# ==========================================
# ATS PORTAL MODELS
# ==========================================

class JobPosting(Base):
    __tablename__ = "ats_job_postings"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False, index=True)
    department = Column(String(120), nullable=True)
    location = Column(String(120), default="Remote", nullable=False)
    experience_required_years = Column(Float, default=0.0, nullable=False)
    description = Column(Text, nullable=False)
    required_skills = Column(JSON, default=list, nullable=False)     # e.g. ["Python", "FastAPI", "LangGraph"]
    preferred_skills = Column(JSON, default=list, nullable=False)    # e.g. ["Docker", "Qdrant"]
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    evaluations = relationship("ATSEvaluation", back_populates="job", cascade="all, delete-orphan", lazy="selectin")


class CandidateResume(Base):
    __tablename__ = "ats_candidate_resumes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_name = Column(String(255), nullable=False)
    candidate_email = Column(String(255), nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    raw_text = Column(Text, nullable=False)
    parsed_data = Column(JSON, default=dict, nullable=False)         # Structured JSON (skills, experience, education, projects)
    formatting_audit = Column(JSON, default=dict, nullable=False)    # Readability flags, missing sections, table warnings
    is_ats_readable = Column(Boolean, default=True, nullable=False)
    total_experience_years = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    evaluations = relationship("ATSEvaluation", back_populates="resume", cascade="all, delete-orphan", lazy="selectin")


class ATSEvaluation(Base):
    __tablename__ = "ats_evaluations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id = Column(String(36), ForeignKey("ats_job_postings.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(String(36), ForeignKey("ats_candidate_resumes.id", ondelete="CASCADE"), nullable=False, index=True)

    # Deterministic Weighted Scores (0 - 100)
    overall_ats_score = Column(Float, nullable=False)
    semantic_experience_score = Column(Float, nullable=False)  # 40% weight
    keyword_skill_score = Column(Float, nullable=False)        # 35% weight
    impact_metrics_score = Column(Float, nullable=False)       # 15% weight
    formatting_structure_score = Column(Float, nullable=False) # 10% weight

    # Detailed Breakdown & Evidence
    matched_skills = Column(JSON, default=list, nullable=False)
    missing_skills = Column(JSON, default=list, nullable=False)
    evidence_citations = Column(JSON, default=list, nullable=False)
    ai_gap_analysis = Column(Text, nullable=True)
    improvement_suggestions = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    job = relationship("JobPosting", back_populates="evaluations")
    resume = relationship("CandidateResume", back_populates="evaluations")

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="candidate")  # "candidate" | "recruiter" | "admin"
    is_active = Column(Boolean, nullable=False, default=True)
    created_by = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor_email = Column(String(255), index=True, nullable=False)
    action = Column(String(64), index=True, nullable=False)
    target_type = Column(String(64), nullable=False)
    target_id = Column(String(255), nullable=True)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
