from typing import List
from backend.app.core.security import require_admin, require_recruiter
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db_session
from backend.app.core.logging import logger
from backend.app.models.schemas import (
    ChunkResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
)
from backend.app.services.document_service import document_service

router = APIRouter()


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_admin)):
    """
    Upload and index a document (PDF, DOCX, TXT, MD, CSV) into the knowledge base.
    Extracts text, creates chunks, computes embeddings, and indexes in Qdrant.
    """
    allowed_extensions = [".pdf", ".docx", ".doc", ".txt", ".md", ".csv", ".json", ".log"]
    filename = file.filename or "unknown.txt"
    if not any(filename.lower().endswith(ext) for ext in allowed_extensions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format. Supported formats: {', '.join(allowed_extensions)}",
        )

    try:
        doc = await document_service.ingest_document(file=file, db=db)
        return DocumentResponse.model_validate(doc)
    except Exception as e:
        logger.error(f"Upload failed for {filename}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST if "scanned or empty" in str(e).lower() or "no text" in str(e).lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process and index document: {str(e)}",
        )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_recruiter)):
    """
    Returns the list of all ingested documents in the knowledge base.
    """
    docs = await document_service.list_documents(db)
    return DocumentListResponse(
        total=len(docs),
        documents=[DocumentResponse.model_validate(d) for d in docs],
    )


@router.get("/{doc_id}", response_model=DocumentDetailResponse)
async def get_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_recruiter)):
    """
    Returns detailed document metadata and its indexed chunks.
    """
    doc = await document_service.get_document(doc_id, db)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    chunks = await document_service.get_document_chunks(doc_id, db)
    response_data = DocumentResponse.model_validate(doc).model_dump()
    response_data["chunks"] = [ChunkResponse.model_validate(c) for c in chunks]
    return DocumentDetailResponse(**response_data)


@router.get("/{doc_id}/chunks", response_model=List[ChunkResponse])
async def get_document_chunks(
    doc_id: str,
    db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_recruiter)):
    """
    Returns the list of chunks for a specific document with token counts and metadata.
    """
    doc = await document_service.get_document(doc_id, db)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    chunks = await document_service.get_document_chunks(doc_id, db)
    return [ChunkResponse.model_validate(c) for c in chunks]


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_admin)):
    """
    Deletes a document from PostgreSQL and purges its vector embeddings from Qdrant.
    """
    deleted = await document_service.delete_document(doc_id, db)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return None
