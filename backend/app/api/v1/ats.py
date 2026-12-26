from backend.app.core.security import require_recruiter, log_audit
from backend.app.models.entities import User
import io
from typing import List
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session as get_db
from backend.app.models.schemas import (
    JobCreateRequest,
    JobResponse,
    ATSEvaluationResponse,
    BulletRewriteRequest,
    BulletRewriteResponse,
    CandidateSearchRequest,
)
from backend.app.services.ats_service import ATSService

router = APIRouter(prefix="/ats", tags=["ATS Portal"])


def get_ats_service() -> ATSService:
    return ATSService()


def _extract_jd_text(filename: str, file_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore").strip()
    if lower.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(file_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {e}")
    if lower.endswith(".docx"):
        try:
            from docx import Document
            doc = Document(io.BytesIO(file_bytes))
            return "\n".join(p.text for p in doc.paragraphs).strip()
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse DOCX: {e}")
    raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT files are supported.")


@router.post("/jobs", response_model=JobResponse, status_code=201)
async def create_job_posting(
    payload: JobCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    return await service.create_job(db, payload)


@router.post("/jobs/upload", response_model=JobResponse, status_code=201)
async def upload_job_posting(
    title: str = Form(...),
    required_skills: str = Form(""),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    if not file.filename or not file.filename.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT job descriptions are supported.")

    file_bytes = await file.read()
    description_text = _extract_jd_text(file.filename, file_bytes)
    if not description_text:
        raise HTTPException(status_code=400, detail="Could not extract readable text from the uploaded file.")

    skills_list = [s.strip() for s in required_skills.split(",") if s.strip()]
    payload = JobCreateRequest(
        title=title.strip(),
        description=description_text,
        required_skills=skills_list,
    )
    return await service.create_job(db, payload)


@router.get("/jobs", response_model=List[JobResponse])
async def list_job_postings(
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    return await service.list_jobs(db)


@router.post("/evaluate", response_model=ATSEvaluationResponse, status_code=201)
async def upload_and_evaluate_resume(
    job_id: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    if not file.filename.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT resumes are supported.")
    file_bytes = await file.read()
    try:
        return await service.evaluate_resume_for_job(db, job_id, file.filename, file_bytes)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/jobs/{job_id}/leaderboard")
async def get_candidate_leaderboard(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    return await service.get_job_leaderboard(db, job_id)


@router.post("/rewrite-bullet", response_model=BulletRewriteResponse)
async def rewrite_resume_bullet(
    payload: BulletRewriteRequest,
    db: AsyncSession = Depends(get_db),
    service: ATSService = Depends(get_ats_service),
):
    try:
        return await service.rewrite_bullet(db, payload.resume_id, payload.job_id, payload.original_bullet)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/search-candidates")
async def semantic_candidate_search(
    payload: CandidateSearchRequest,
    service: ATSService = Depends(get_ats_service),
):
    return await service.semantic_candidate_search(payload.query, payload.top_k, payload.min_score)

@router.delete("/jobs/{job_id}", status_code=200)
async def delete_job_posting(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    """Delete a job posting by ID (Admin only)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can permanently delete job postings.")
    deleted = await ATSService().delete_job(db, job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Job posting not found.")
    await log_audit(db, actor_email=current_user.email, action="DELETE_JOB", target_type="job", target_id=job_id, details=f"Deleted job posting: {job_id}")
    return {"status": "deleted", "job_id": job_id}


@router.patch("/jobs/{job_id}/toggle-status", status_code=200)
async def toggle_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    """Close or reopen a job posting (Recruiter & Admin)."""
    from sqlalchemy import select
    from backend.app.models.entities import JobPosting

    res = await db.execute(select(JobPosting).where(JobPosting.id == job_id))
    job = res.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    job.is_active = not job.is_active
    await db.commit()
    await db.refresh(job)

    state_label = "reopened" if job.is_active else "closed"
    await log_audit(
        db,
        actor_email=current_user.email,
        action="TOGGLE_JOB_STATUS",
        target_type="job",
        target_id=job_id,
        details=f"Job '{job.title}' ({job_id}) {state_label}",
    )
    return {"status": state_label, "job_id": job_id, "is_active": job.is_active}


@router.delete("/evaluations/{evaluation_id}", status_code=200)
async def delete_candidate_evaluation(
    evaluation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    """Admin-only: Delete a candidate evaluation from the leaderboard."""
    if getattr(current_user, "role", None) != "admin":
        raise HTTPException(status_code=403, detail="Only admins can delete candidates from the leaderboard.")

    from sqlalchemy import select, delete
    from backend.app.models.entities import ATSEvaluation

    res = await db.execute(select(ATSEvaluation).where(ATSEvaluation.id == evaluation_id))
    ev = res.scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=404, detail="Candidate evaluation not found.")

    await db.execute(delete(ATSEvaluation).where(ATSEvaluation.id == evaluation_id))
    await db.commit()

    await log_audit(
        db,
        actor_email=current_user.email,
        action="DELETE_CANDIDATE",
        target_type="evaluation",
        target_id=evaluation_id,
        details=f"Deleted candidate evaluation: {evaluation_id} (resume_id={ev.resume_id})",
    )
    return {"status": "deleted", "evaluation_id": evaluation_id}
