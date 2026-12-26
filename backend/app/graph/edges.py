from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.graph.state import GraphState


def rewrite_attempts(state: GraphState) -> int:
    """Max of stored counter and rewriter visits in the trace (loop-safe)."""
    stored = state.get("rewrite_count")
    try:
        stored_n = int(stored or 0)
    except (TypeError, ValueError):
        stored_n = 0
    steps = state.get("node_steps") or []
    visits = sum(
        1 for s in steps if isinstance(s, dict) and s.get("node_name") == "rewriter"
    )
    return max(stored_n, visits)


def route_after_analyzer(state: GraphState) -> str:
    """
    Decides whether to route to document retrieval or direct conversation based on intent.
    """
    intent = state.get("intent", "RAG_SEARCH")
    logger.info(f"--- [Edge: Analyzer Routing] Intent: {intent} ---")

    if intent == "DIRECT_CHAT":
        return "direct_answer"
    return "retriever"


def route_after_grader(state: GraphState) -> str:
    """
    Generate whenever any retrieved context exists. Rewrite only if retrieval
    returned nothing and the rewrite budget remains.
    """
    quality = (state.get("retrieval_quality") or "").upper()
    graded_docs = state.get("graded_documents") or []
    retrieved_docs = state.get("documents") or []
    attempts = rewrite_attempts(state)
    try:
        max_rewrites = int(getattr(settings, "MAX_REWRITE_COUNT", 2) or 2)
    except (TypeError, ValueError):
        max_rewrites = 2

    logger.info(
        f"--- [Edge: Grader Routing] Quality: {quality}, Graded: {len(graded_docs)}, "
        f"Retrieved: {len(retrieved_docs)}, Rewrites: {attempts}/{max_rewrites} ---"
    )

    if graded_docs or retrieved_docs or quality in ("ADEQUATE", "PARTIAL"):
        return "generator"

    if attempts < max_rewrites:
        logger.info("--- [Edge: Grader Routing] Triggering Query Rewriter ---")
        return "rewriter"

    logger.info("--- [Edge: Grader Routing] Max rewrites reached, proceeding to generator ---")
    return "generator"
