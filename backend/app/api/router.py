from fastapi import APIRouter
from backend.app.api.v1 import chat, documents, health, ats, auth

api_router = APIRouter()

api_router.include_router(chat.router, prefix="/chat", tags=["Chat & CRAG Execution"])
api_router.include_router(documents.router, prefix="/documents", tags=["Document Management"])
api_router.include_router(health.router, prefix="/health", tags=["System Health & Diagnostics"])
api_router.include_router(ats.router)
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication & RBAC"])
