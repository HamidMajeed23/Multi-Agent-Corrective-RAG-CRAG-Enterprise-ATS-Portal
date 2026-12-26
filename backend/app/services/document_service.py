import os
import shutil
import uuid
from typing import Any, Dict, List, Optional
from fastapi import UploadFile
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.models.entities import Document, DocumentChunk, DocumentStatus
from backend.app.rag.chunker import RecursiveMetadataChunker
from backend.app.rag.loader import MultiFormatDocumentLoader
from backend.app.rag.vector_store import vector_store_service


class DocumentService:
    """
    Handles end-to-end document lifecycle: upload, parsing, chunking,
    vector embedding indexing, status tracking, and deletion.
    """

    def __init__(self):
        self.chunker = RecursiveMetadataChunker()
        self.vector_store = vector_store_service

    async def ingest_document(
        self,
        file: UploadFile,
        db: AsyncSession,
    ) -> Document:
        doc_id = str(uuid.uuid4())
        original_filename = file.filename or f"document_{doc_id}.txt"
        file_ext = os.path.splitext(original_filename)[1].lower()

        # Save to local disk
        stored_path = os.path.join(settings.UPLOAD_DIR, f"{doc_id}_{original_filename}")
        with open(stored_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = os.path.getsize(stored_path)

        # Create Document record
        doc = Document(
            id=doc_id,
            filename=original_filename,
            file_type=file_ext.replace(".", ""),
            file_size=file_size,
            status=DocumentStatus.PROCESSING,
            total_chunks=0,
            metadata_json={"stored_path": stored_path},
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)

        logger.info(f"Created Document record: id={doc_id}, file='{original_filename}', size={file_size} bytes")

        try:
            # 1. Load multi-format document pages
            pages = MultiFormatDocumentLoader.load(stored_path, original_filename=original_filename)

            # 2. Chunk pages with metadata injection
            chunks = self.chunker.chunk_pages(pages, document_id=doc_id, document_name=original_filename)

            if not chunks:
                raise ValueError(
                    "No text content could be extracted from the document. "
                    "Scanned image-only PDFs need GOOGLE_API_KEY for OCR; then re-upload the file."
                )

            # 3. Vectorize and Upsert to Qdrant
            chunk_dicts = [
                {
                    "document_id": doc_id,
                    "document_name": original_filename,
                    "chunk_index": c.chunk_index,
                    "content": c.content,
                    "injected_content": c.injected_content,
                    "tokens_count": c.tokens_count,
                    "metadata": c.metadata,
                }
                for c in chunks
            ]
            vector_ids = await self.vector_store.upsert_chunks(chunk_dicts)

            # 4. Save Chunk entities in SQL DB
            for chunk_item, v_id in zip(chunks, vector_ids):
                db_chunk = DocumentChunk(
                    id=str(uuid.uuid4()),
                    document_id=doc_id,
                    chunk_index=chunk_item.chunk_index,
                    content=chunk_item.content,
                    tokens_count=chunk_item.tokens_count,
                    vector_id=v_id,
                    metadata_json=chunk_item.metadata,
                )
                db.add(db_chunk)

            # 5. Update Document status to INDEXED
            doc.status = DocumentStatus.INDEXED
            doc.total_chunks = len(chunks)
            doc.error_message = None
            await db.commit()
            await db.refresh(doc)

            logger.info(f"Successfully indexed document id={doc_id} with {len(chunks)} chunks.")
            return doc

        except Exception as e:
            logger.error(f"Error during ingestion of document {doc_id}: {str(e)}", exc_info=True)
            doc.status = DocumentStatus.FAILED
            doc.error_message = str(e)
            await db.commit()
            await db.refresh(doc)
            raise

    async def list_documents(self, db: AsyncSession) -> List[Document]:
        stmt = select(Document).order_by(Document.created_at.desc())
        res = await db.execute(stmt)
        return list(res.scalars().all())

    async def get_document(self, doc_id: str, db: AsyncSession) -> Optional[Document]:
        stmt = select(Document).where(Document.id == doc_id)
        res = await db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_document_chunks(self, doc_id: str, db: AsyncSession) -> List[DocumentChunk]:
        stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index.asc())
        res = await db.execute(stmt)
        return list(res.scalars().all())

    async def delete_document(self, doc_id: str, db: AsyncSession) -> bool:
        doc = await self.get_document(doc_id, db)
        if not doc:
            return False

        # 1. Delete vectors from Qdrant
        await self.vector_store.delete_by_document_id(doc_id)

        # 2. Delete file from disk
        stored_path = doc.metadata_json.get("stored_path") if doc.metadata_json else None
        if stored_path and os.path.exists(stored_path):
            try:
                os.remove(stored_path)
            except Exception as e:
                logger.warning(f"Could not delete physical file {stored_path}: {str(e)}")

        # 3. Delete Document record (cascade deletes chunks)
        await db.delete(doc)
        await db.commit()
        logger.info(f"Deleted document id={doc_id} and all associated chunks.")
        return True


document_service = DocumentService()
