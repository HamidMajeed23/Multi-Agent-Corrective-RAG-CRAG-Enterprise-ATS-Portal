import json
from typing import List

from backend.app.core.security import require_admin, require_recruiter
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import AsyncSessionLocal, get_db_session
from backend.app.models.schemas import (
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    ChatSessionResponse,
)
from backend.app.services.chat_service import chat_service

router = APIRouter()


@router.post("", response_model=ChatResponse)
@router.post("/", response_model=ChatResponse, include_in_schema=False)
async def chat_endpoint(request: ChatRequest, _rbac_user = Depends(require_recruiter)):
    """Chat with the agentic CRAG system (non-streaming)."""
    try:
        async with AsyncSessionLocal() as db:
            result = await chat_service.execute_chat(
                request.message, request.session_id, request.document_ids, db
            )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/history/{session_id}", response_model=ChatHistoryResponse)
async def chat_history(session_id: str, _rbac_user = Depends(require_recruiter)):
    """Retrieve persisted chat history for a session."""
    async with AsyncSessionLocal() as db:
        history = await chat_service.get_session_messages(session_id, db)
    return {
        "session_id": session_id,
        "messages": [{"role": m.role.value, "content": m.content} for m in history],
    }


@router.post("/stream")
async def chat_stream(request: ChatRequest, _rbac_user = Depends(require_recruiter)):
    """SSE streaming chat compatible with the frontend."""
    generator = chat_service.stream_chat(request.message, request.session_id, request.document_ids)
    return StreamingResponse(generator, media_type="text/event-stream")


@router.get("/sessions", response_model=List[ChatSessionResponse])
async def list_sessions(db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_recruiter)):
    """List all chat sessions."""
    sessions = await chat_service.list_sessions(db)
    results = []
    for s in sessions:
        data = {
            "id": s.id,
            "title": s.title,
            "created_at": s.created_at,
            "updated_at": s.updated_at,
            "messages_count": len(s.messages) if getattr(s, "messages", None) is not None else 0,
        }
        results.append(ChatSessionResponse(**data))
    return results


@router.get("/sessions/{session_id}/messages")
async def session_messages(session_id: str, db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_recruiter)):
    """Messages for a session (frontend-compatible shape)."""
    messages = await chat_service.get_session_messages(session_id, db)
    return [
        {
            "id": m.id,
            "session_id": m.session_id,
            "role": m.role.value,
            "content": m.content,
            "citations": m.citations_json or [],
            "node_steps": m.node_steps_json or [],
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in messages
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: str, db: AsyncSession = Depends(get_db_session), _rbac_user = Depends(require_admin)):
    await chat_service.delete_session(session_id, db)
    return None
