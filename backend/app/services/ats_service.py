import os
import re
import json
import uuid
import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from qdrant_client.models import Distance, VectorParams, PointStruct

from backend.app.core.config import settings
from backend.app.models.entities import JobPosting, CandidateResume, ATSEvaluation
from backend.app.models.schemas import (
    JobCreateRequest,
    ATSEvaluationResponse,
    ScoreBreakdown,
    FormattingAuditSchema,
    BulletRewriteResponse,
)
from backend.app.rag.loader import MultiFormatDocumentLoader
from backend.app.rag.cleaner import TextCleaner
from backend.app.rag.embeddings import EmbeddingFactory
from backend.app.rag.vector_store import vector_store_service
from backend.app.graph.ats_workflow import ats_evaluation_graph
from backend.app.services.llm import get_llm

logger = logging.getLogger("advanced_rag.ats_service")

ATS_JOBS_COLLECTION = "ats_jobs"
ATS_RESUMES_COLLECTION = "ats_resumes"


class ATSService:
    _shared_vs_manager = None

    def __init__(self):
        self.loader = MultiFormatDocumentLoader()
        self.cleaner = TextCleaner()
        self.embeddings = EmbeddingFactory.get_embeddings()
        if ATSService._shared_vs_manager is None:
            ATSService._shared_vs_manager = vector_store_service
        self.vs_manager = ATSService._shared_vs_manager
        self._ensure_ats_collections()

    def _ensure_ats_collections(self):
        client = self.vs_manager.client
        existing = {c.name for c in client.get_collections().collections}
        for col_name in (ATS_JOBS_COLLECTION, ATS_RESUMES_COLLECTION):
            if col_name not in existing:
                client.create_collection(
                    collection_name=col_name,
                    vectors_config=VectorParams(size=len(self.embeddings.embed_query("dim_check")), distance=Distance.COSINE),
                )
                logger.info(f"Created Qdrant collection: {col_name}")

    async def create_job(self, db: AsyncSession, payload: JobCreateRequest) -> JobPosting:
        job = JobPosting(
            title=payload.title,
            department=payload.department,
            location=payload.location,
            experience_required_years=payload.experience_required_years,
            description=payload.description,
            required_skills=payload.required_skills,
            preferred_skills=payload.preferred_skills,
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        # Index Job Description in Qdrant
        job_text = f"{job.title} | Skills: {', '.join(job.required_skills)} | {job.description}"
        vector = self.embeddings.embed_query(job_text[:3000])
        self.vs_manager.client.upsert(
            collection_name=ATS_JOBS_COLLECTION,
            points=[
                PointStruct(
                    id=str(job.id),
                    vector=vector,
                    payload={
                        "job_id": str(job.id),
                        "title": job.title,
                        "required_skills": job.required_skills,
                        "description": job.description[:1500],
                    },
                )
            ],
        )
        return job

    async def list_jobs(self, db: AsyncSession) -> List[JobPosting]:
        result = await db.execute(select(JobPosting).where(JobPosting.is_active == True).order_by(desc(JobPosting.created_at)))
        return list(result.scalars().all())

    async def evaluate_resume_for_job(
        self,
        db: AsyncSession,
        job_id: str,
        filename: str,
        file_bytes: bytes,
    ) -> ATSEvaluationResponse:
        job_res = await db.execute(select(JobPosting).where(JobPosting.id == job_id))
        job = job_res.scalar_one_or_none()
        if not job:
            raise ValueError(f"Job posting not found: {job_id}")

        # Save uploaded resume file
        ats_upload_dir = os.path.join(settings.UPLOAD_DIR, "resumes")
        os.makedirs(ats_upload_dir, exist_ok=True)
        unique_name = f"{uuid.uuid4()}_{filename}"
        saved_path = os.path.join(ats_upload_dir, unique_name)
        with open(saved_path, "wb") as f:
            f.write(file_bytes)

        # Extract & Clean Resume Text using existing RAG loader
        loaded_docs = self.loader.load(saved_path)
        raw_text = "\n\n".join([self.cleaner.clean(d.content) for d in loaded_docs])

        # Execute 4-Node LangGraph ATS Evaluation Pipeline
        graph_result = await ats_evaluation_graph.ainvoke({
            "raw_resume_text": raw_text,
            "job_title": job.title,
            "job_description": job.description,
            "required_skills": job.required_skills or [],
            "preferred_skills": job.preferred_skills or [],
            "experience_required_years": job.experience_required_years,
        })

        parsed_resume = graph_result["parsed_resume"]
        formatting_audit = graph_result["formatting_audit"]

        # Persist CandidateResume in PostgreSQL
        resume_record = CandidateResume(
            candidate_name=(
                parsed_resume.get("candidate_name").strip()
                if parsed_resume.get("candidate_name")
                and parsed_resume.get("candidate_name").strip().lower() not in {"unknown", "unknown candidate", "n/a", "none"}
                and not parsed_resume.get("candidate_name").strip().startswith("[")
                else filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").title()
            ),
            candidate_email=parsed_resume.get("email"),
            filename=filename,
            file_path=saved_path,
            raw_text=raw_text,
            parsed_data=parsed_resume,
            formatting_audit=formatting_audit,
            is_ats_readable=formatting_audit.get("is_ats_readable", True),
            total_experience_years=float(parsed_resume.get("total_experience_years", 0.0)),
        )
        db.add(resume_record)
        await db.commit()
        await db.refresh(resume_record)

        # Persist ATSEvaluation in PostgreSQL
        eval_record = ATSEvaluation(
            job_id=job.id,
            resume_id=resume_record.id,
            overall_ats_score=graph_result["overall_ats_score"],
            semantic_experience_score=graph_result["semantic_experience_score"],
            keyword_skill_score=graph_result["keyword_skill_score"],
            impact_metrics_score=graph_result["impact_metrics_score"],
            formatting_structure_score=graph_result["formatting_structure_score"],
            matched_skills=graph_result["matched_skills"],
            missing_skills=graph_result["missing_skills"],
            evidence_citations=graph_result["evidence_citations"],
            ai_gap_analysis=graph_result["ai_gap_analysis"],
            improvement_suggestions=graph_result["improvement_suggestions"],
        )
        db.add(eval_record)
        await db.commit()
        await db.refresh(eval_record)

        # Index Resume Vector in Qdrant for Recruiter Semantic Search
        resume_vec = self.embeddings.embed_query(raw_text[:3500])
        self.vs_manager.client.upsert(
            collection_name=ATS_RESUMES_COLLECTION,
            points=[
                PointStruct(
                    id=str(resume_record.id),
                    vector=resume_vec,
                    payload={
                        "resume_id": str(resume_record.id),
                        "job_id": str(job.id),
                        "candidate_name": resume_record.candidate_name,
                        "candidate_email": resume_record.candidate_email,
                        "skills": parsed_resume.get("skills", []),
                        "experience_years": resume_record.total_experience_years,
                        "overall_ats_score": eval_record.overall_ats_score,
                        "snippet": raw_text[:600],
                    },
                )
            ],
        )

        return ATSEvaluationResponse(
            evaluation_id=eval_record.id,
            job_id=job.id,
            resume_id=resume_record.id,
            candidate_name=resume_record.candidate_name,
            job_title=job.title,
            scores=ScoreBreakdown(
                overall_ats_score=eval_record.overall_ats_score,
                semantic_experience_score=eval_record.semantic_experience_score,
                keyword_skill_score=eval_record.keyword_skill_score,
                impact_metrics_score=eval_record.impact_metrics_score,
                formatting_structure_score=eval_record.formatting_structure_score,
            ),
            matched_skills=eval_record.matched_skills,
            missing_skills=eval_record.missing_skills,
            formatting_audit=FormattingAuditSchema(**formatting_audit),
            evidence_citations=eval_record.evidence_citations,
            ai_gap_analysis=eval_record.ai_gap_analysis,
            improvement_suggestions=eval_record.improvement_suggestions,
            bullet_audit=self._analyze_bullets(resume_record.raw_text),
            created_at=eval_record.created_at,
        )

    async def get_job_leaderboard(self, db: AsyncSession, job_id: str) -> List[Dict[str, Any]]:
        stmt = (
            select(ATSEvaluation, CandidateResume)
            .join(CandidateResume, ATSEvaluation.resume_id == CandidateResume.id)
            .where(ATSEvaluation.job_id == job_id)
            .order_by(desc(ATSEvaluation.overall_ats_score))
        )
        rows = (await db.execute(stmt)).all()
        return [
            {
                "evaluation_id": ev.id,
                "resume_id": res.id,
                "candidate_name": res.candidate_name,
                "candidate_email": res.candidate_email,
                "total_experience_years": res.total_experience_years,
                "overall_ats_score": ev.overall_ats_score,
                "semantic_experience_score": ev.semantic_experience_score,
                "keyword_skill_score": ev.keyword_skill_score,
                "matched_skills": ev.matched_skills,
                "missing_skills": ev.missing_skills,
                "is_ats_readable": res.is_ats_readable,
                "evaluated_at": ev.created_at,
            }
            for ev, res in rows
        ]

    async def rewrite_bullet(
        self, db: AsyncSession, resume_id: str, job_id: str, original_bullet: str
    ) -> BulletRewriteResponse:
        job = (await db.execute(select(JobPosting).where(JobPosting.id == job_id))).scalar_one_or_none()
        resume = (await db.execute(select(CandidateResume).where(CandidateResume.id == resume_id))).scalar_one_or_none()
        if not job or not resume:
            raise ValueError("Job or Resume not found.")

        llm = get_llm()
        prompt = f"""Rewrite the following resume bullet point to be ATS-optimized for the target job while remaining 100% truthful to the candidate's actual background.
Use a strong action verb, naturally integrate relevant missing keywords from the job if truthful, and highlight measurable impact.

Target Job: {job.title}
Target Skills: {', '.join(job.required_skills or [])}
Original Bullet: "{original_bullet}"

Return ONLY valid JSON:
{{
  "rewritten_bullet": "Improved ATS bullet",
  "added_keywords": ["keyword1", "keyword2"],
  "rationale": "1 sentence explanation of why this improves ATS ranking"
}}
"""
        resp = await llm.ainvoke(prompt)
        clean_json = re.sub(r"^```json\s*|\s*```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
        data = json.loads(clean_json)
        return BulletRewriteResponse(
            original_bullet=original_bullet,
            rewritten_bullet=data.get("rewritten_bullet", original_bullet),
            added_keywords=data.get("added_keywords", []),
            rationale=data.get("rationale", "Enhanced clarity, action verb strength, and keyword alignment."),
        )

    async def semantic_candidate_search(self, query: str, top_k: int = 5, min_score: float = 0.0) -> List[Dict[str, Any]]:
        query_vec = self.embeddings.embed_query(query)
        resp = self.vs_manager.client.query_points(
            collection_name=ATS_RESUMES_COLLECTION,
            query=query_vec,
            limit=top_k,
        )
        hits = resp.points
        results = []
        for hit in hits:
            payload = hit.payload or {}
            if payload.get("overall_ats_score", 0.0) >= min_score:
                results.append({
                    "resume_id": payload.get("resume_id"),
                    "candidate_name": payload.get("candidate_name"),
                    "candidate_email": payload.get("candidate_email"),
                    "experience_years": payload.get("experience_years"),
                    "overall_ats_score": payload.get("overall_ats_score"),
                    "semantic_match_score": round(float(hit.score) * 100, 2),
                    "skills": payload.get("skills", []),
                    "evidence_snippet": payload.get("snippet", ""),
                })
        return results





    async def delete_job(self, db: AsyncSession, job_id: str) -> bool:
        job = (await db.execute(select(JobPosting).where(JobPosting.id == job_id))).scalar_one_or_none()
        if not job:
            return False
        await db.delete(job)
        await db.commit()
        return True

    def _analyze_bullets(self, resume_text: str) -> List[Dict[str, Any]]:
        """Auto-detect up to 4 weakest/unquantified resume bullets, synced with ats_workflow.py."""
        WEAK_STARTERS = (
            "worked on", "helped", "assisted", "responsible for", "handled",
            "did ", "made ", "tasked with", "involved in", "participated in",
            "managed to", "tried to", "duties included",
        )
        WEAK_WORDS = (
            "various", "multiple", "several", "many", "some", "good", "better",
            "helped", "assisted", "worked", "etc", "stuff", "things", "successfully",
        )
        BULLET_CHARS = ("\u2022", "\u2023", "\u25e6", "\u2043", "\u2219", "\u25aa", "\u25b8", "\u27a2", "\u2013", "\u2014", "-", "*", "?", "?")
        METRIC_RE = re.compile(
            r"(\d+%|\$\d+|\d+\+|\d+x|\d+\s*(users|ms|seconds|requests|clients|projects|models|years))",
            re.IGNORECASE,
        )
        lines = [ln.strip() for ln in (resume_text or "").splitlines() if ln.strip()]
        bullets = []
        for ln in lines:
            # Skip contact/header/pipe-heavy lines, Skills category rows (contain ":"), and lowercase wrapped fragments
            if "@" in ln or "|" in ln or ln.upper() == ln or ln[0].islower():
                continue
            if ":" in ln and ln.count(",") >= 2:
                continue
            is_bullet = ln.startswith(BULLET_CHARS) or bool(re.match(r"^\d+[\.)]\s+", ln))
            if is_bullet or len(ln.split()) >= 6:
                clean = re.sub(
                    r"^[\u2022\u2023\u25e6\u2043\u2219\u25aa\u25b8\u27a2\u2013\u2014\-*??]+\s*|^\d+[\.)]\s+",
                    "",
                    ln,
                ).strip()
                if 25 <= len(clean) <= 320:
                    bullets.append(clean)

        flagged: List[Dict[str, Any]] = []
        skip_keywords = (
            "certified", "certification", "certificate", "microsoft certified",
            "aws certified", "google certified", "coursera", "udemy",
            "bs information technology", "bs-it", "bachelor of", "master of",
            "b.s.", "m.s.", "superior university", "university,", "college,",
            "high school", "cgpa", "gpa", "ongoing)", "motivated bs-it",
            "aspiring ai engineer", "seeking an ai", "summary", "objective",
        )
        for b in bullets:
            low = b.lower()
            # Skip education, certification, objective/summary, and bare title-with-date lines
            if any(k in low for k in skip_keywords):
                continue
            if not b.lstrip().startswith(("\u2022", "-", "*", "\u25aa", "\u25e6", "\u25cf", "\u2013")):
                continue
            if re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+20\d{2}\s*[\u2013\u2014-]\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|present|ongoing)", low):
                continue
            has_metric = bool(METRIC_RE.search(b))
            weak_start = next((s for s in WEAK_STARTERS if low.startswith(s)), None)
            found_weak = sorted(list({
                w for w in WEAK_WORDS if re.search(rf"\b{re.escape(w)}\b", low)
            }))

            if weak_start or (not has_metric and len(b.split()) < 11):
                reason = (
                    f"Starts with weak phrase '{weak_start.strip()}' and lacks measurable impact."
                    if weak_start and not has_metric
                    else f"Starts with weak phrase '{weak_start.strip()}'."
                    if weak_start
                    else "Missing measurable metrics (%, $, numbers, or time/scale)."
                )
                flagged.append({
                    "bullet": b,
                    "severity": "weak_bullet",
                    "reason": reason,
                    "weak_words": ([weak_start.strip()] if weak_start else []) + found_weak,
                })
            elif found_weak or not has_metric:
                parts = []
                if found_weak:
                    parts.append(f"weak word(s): {', '.join(found_weak)}")
                if not has_metric:
                    parts.append("measurable metrics (%, $, numbers)")
                flagged.append({
                    "bullet": b,
                    "severity": "minor_polish",
                    "reason": "Needs " + " and ".join(parts) + " for stronger ATS impact.",
                    "weak_words": found_weak,
                })

        flagged.sort(key=lambda x: 0 if x["severity"] == "weak_bullet" else 1)
        return flagged[:4]
