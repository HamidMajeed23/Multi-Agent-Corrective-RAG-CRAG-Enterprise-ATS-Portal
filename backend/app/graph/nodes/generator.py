import time
from datetime import datetime, timezone
from typing import Any, Dict, List

try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    HumanMessage = None
    SystemMessage = None
from backend.app.core.logging import logger
from backend.app.graph.state import GraphState
from backend.app.rag.content_quality import is_inventory_question, usable_documents
from backend.app.services.llm import get_llm


def _message_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            elif hasattr(item, "text"):
                parts.append(str(item.text))
        return "\n".join(parts)
    return str(content)


async def generator_node(state: GraphState) -> Dict[str, Any]:
    """
    Document-Grounded Generator:
    Synthesizes a detailed answer from graded chunks, then retrieved chunks,
    then any indexed corpus chunks — so an indexed document always produces an answer.
    """
    start_time = time.time()
    question = state["question"]
    docs: List[Dict[str, Any]] = usable_documents(state.get("graded_documents") or [])
    if not docs:
        docs = usable_documents(state.get("documents") or [])
    if not docs:
        try:
            from backend.app.rag.vector_store import vector_store_service

            docs = usable_documents(
                await vector_store_service.get_all_document_chunks(
                    document_ids=state.get("document_ids"),
                    limit=24,
                )
            )
            if not docs:
                docs = usable_documents(
                    await vector_store_service.get_all_document_chunks(
                        document_ids=None,
                        limit=24,
                    )
                )
        except Exception as e:
            logger.warning(f"Generator corpus fallback failed: {e}")

    logger.info(f"--- [Node: Generator] Generating grounded answer with {len(docs)} chunks ---")

    if is_inventory_question(question):
        names = sorted({d.get("document_name") or "Untitled" for d in docs})
        if names:
            listing = "\n".join(f"- **{name}**" for name in names)
            inventory_msg = (
                "The knowledge base currently contains these indexed documents with extractable text:\n\n"
                f"{listing}\n\n"
                "Ask a specific question about their content to get a grounded answer."
            )
        else:
            empty_names = sorted(
                {
                    d.get("document_name")
                    for d in list(state.get("documents") or []) + list(state.get("graded_documents") or [])
                    if d.get("document_name")
                }
            )
            named = f" Indexed file(s): {', '.join(empty_names)}." if empty_names else ""
            inventory_msg = (
                "The knowledge base has no documents with extractable text."
                f"{named} "
                "A scanned PDF was likely uploaded without a text layer. "
                "Re-upload it after configuring GOOGLE_API_KEY (OCR) or use a text-based PDF, DOCX, or TXT file."
            )
        duration_ms = (time.time() - start_time) * 1000
        step_record = {
            "node_name": "generator",
            "status": "completed",
            "duration_ms": round(duration_ms, 2),
            "details": {"citations_count": 0, "inventory_listing": True},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        current_steps = list(state.get("node_steps", []))
        current_steps.append(step_record)
        return {
            "generation": inventory_msg,
            "answer": inventory_msg,
            "citations": [],
            "node_steps": current_steps,
        }

    llm = get_llm()
    citations: List[Dict[str, Any]] = []

    for idx, doc in enumerate(docs):
        content = doc.get("content") or ""
        snippet = content[:200] + "..." if len(content) > 200 else content
        citations.append({
            "id": doc.get("chunk_id", str(idx)),
            "document_id": doc.get("document_id", ""),
            "document_name": doc.get("document_name", "Document"),
            "chunk_index": doc.get("chunk_index", idx),
            "page": doc.get("page", 1),
            "text_snippet": snippet,
            "score": doc.get("relevance_grade") or doc.get("rerank_score") or doc.get("score"),
            "metadata": doc.get("metadata", {}),
        })

    if not docs:
        fallback_msg = (
            "I could not find usable text in the knowledge base for this question. "
            "If you uploaded a scanned PDF, it had no extractable text layer — re-upload after setting "
            "GOOGLE_API_KEY so pages can be OCR'd, or upload a text-based PDF, DOCX, or TXT file."
        )
        duration_ms = (time.time() - start_time) * 1000
        step_record = {
            "node_name": "generator",
            "status": "completed",
            "duration_ms": round(duration_ms, 2),
            "details": {"citations_count": 0, "fallback_applied": True},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        current_steps = list(state.get("node_steps", []))
        current_steps.append(step_record)
        return {
            "generation": fallback_msg,
            "answer": fallback_msg,
            "citations": [],
            "node_steps": current_steps,
        }

    context_blocks = []
    for idx, doc in enumerate(docs):
        doc_name = doc.get("document_name", f"Doc_{idx+1}")
        page = doc.get("page", 1)
        context_blocks.append(
            f"--- SOURCE [{doc_name}, Page {page}] ---\n{doc.get('content', '')}"
        )
    formatted_context = "\n\n".join(context_blocks)

    system_prompt = """You are a senior enterprise knowledge assistant. Answer the user's question with high precision, professional tone, and clarity based STRICTLY on the provided Context Sources.

Rules:
1. Ground every factual claim in the provided context sources.
2. Whenever you state a fact or quote from a source, append an inline citation in the format: `[Doc: <document_name>, Page: <page_number>]`.
3. If the context does not fully answer the question, clearly specify what is known from the documents and what remains unspecified.
4. Never invent details, URLs, or facts not present in the context.
5. Use markdown formatting (bullet points, bold text, code blocks) to make the answer easily readable.
"""

    user_content = f"Context Sources:\n{formatted_context}\n\nUser Question: {question}"

    generation = ""
    if llm is not None:
        try:
            response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_content),
            ])
            generation = _message_text(getattr(response, "content", response))
        except Exception as e:
            logger.error(f"Error during LLM answer generation: {str(e)}", exc_info=True)
            generation = ""
    else:
        logger.warning("Generator LLM is unavailable; refusing to dump raw chunks as a fake answer.")

    if not generation.strip():
        sources = ", ".join(sorted({d.get("document_name") or "document" for d in docs}))
        generation = (
            f"Retrieved context from {sources}, but the language model is not configured "
            f"(missing GOOGLE_API_KEY / LLM). Copy `.env.example` to `.env` and restart the backend, "
            f"then ask again. I will not treat empty or scanned-PDF placeholders as an answer."
        )

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "generator",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {
            "citations_count": len(citations),
            "generation_length": len(generation),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(f"--- [Node: Generator] Answer generated successfully ({len(generation)} chars) ---")

    return {
        "generation": generation,
        "answer": generation,
        "citations": citations,
        "node_steps": current_steps,
    }
