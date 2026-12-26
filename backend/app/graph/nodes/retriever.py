import time
from datetime import datetime, timezone
from typing import Any, Dict
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.graph.state import GraphState
from backend.app.graph.nodes.citation_checker import optimize_context_documents
from backend.app.rag.hybrid_retriever import hybrid_retriever
from backend.app.rag.reranker import reranker
from backend.app.rag.vector_store import vector_store_service
from backend.app.rag.content_quality import usable_documents


async def retriever_node(state: GraphState) -> Dict[str, Any]:
    """
    Executes hybrid retrieval (Dense Vector + BM25 with RRF) followed by
    Cross-Encoder neural reranking, duplicate removal, and context length control.
    """
    start_time = time.time()

    active_query = (
        state.get("rewritten_question")
        or state.get("rewritten_query")
        or state["question"]
    )
    doc_ids = state.get("document_ids")

    logger.info(f"--- [Node: Retriever] Searching with active query: '{active_query}' ---")

    retrieved_candidates = await hybrid_retriever.retrieve(
        query=active_query,
        top_k=settings.RETRIEVAL_TOP_K,
        document_ids=doc_ids,
    )

    reranked_docs = await reranker.rerank(
        query=active_query,
        documents=retrieved_candidates,
        top_n=settings.RERANK_TOP_N,
    )

    optimized_docs = usable_documents(
        optimize_context_documents(
            reranked_docs,
            max_chars=getattr(settings, "MAX_CONTEXT_CHARS", 12000),
        )
    )

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "retriever",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {
            "active_query": active_query,
            "candidates_found": len(retrieved_candidates),
            "reranked_retained": len(reranked_docs),
            "context_optimized": len(optimized_docs),
            "sources": [d.get("document_name") for d in optimized_docs],
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(f"--- [Node: Retriever] Finished. Retained {len(optimized_docs)} chunks ---")

    if not optimized_docs:
        logger.warning("Retriever got no hybrid hits; loading indexed chunks from store/DB.")
        corpus = await vector_store_service.get_all_document_chunks(
            document_ids=doc_ids,
            limit=settings.RETRIEVAL_TOP_K,
        )
        if not corpus and doc_ids:
            corpus = await vector_store_service.get_all_document_chunks(
                document_ids=None,
                limit=settings.RETRIEVAL_TOP_K,
            )
        optimized_docs = corpus[: settings.RETRIEVAL_TOP_K]

    rewrite_count = int(state.get("rewrite_count") or 0)
    return {
        "documents": optimized_docs,
        "rewrite_count": rewrite_count,
        "retry_count": int(state.get("retry_count") or rewrite_count),
        "rewritten_question": state.get("rewritten_question"),
        "rewritten_query": state.get("rewritten_query") or state.get("rewritten_question"),
        "node_steps": current_steps,
    }
