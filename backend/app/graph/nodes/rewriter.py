import time
from datetime import datetime, timezone
from typing import Any, Dict
try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    HumanMessage = None
    SystemMessage = None
from backend.app.core.logging import logger
from backend.app.services.llm import get_llm
from backend.app.graph.state import GraphState
from backend.app.models.schemas import QueryRewriteOutput


async def rewriter_node(state: GraphState) -> Dict[str, Any]:
    """
    Corrective RAG Query Reformulator:
    Transforms poor or ambiguous queries into expanded, context-rich search expressions
    to recover missed documents during hybrid retrieval.
    """
    start_time = time.time()
    question = state["question"]
    rewrite_count = state.get("rewrite_count", 0) + 1
    suggested_focus = state.get("suggested_rewrite_focus", "")
    history = state.get("chat_history", [])

    logger.info(f"--- [Node: Rewriter] Reformulating query (Iteration #{rewrite_count}): '{question}' ---")

    llm = get_llm()
    rewritten_query = question
    search_terms = []
    rationale = "Default query expansion"

    system_prompt = """You are an expert search query reformulator for an enterprise vector & keyword retrieval engine.
The previous retrieval attempt yielded insufficient or irrelevant documents.
Analyze the user's question and any chat history to formulate a clearer, keyword-dense, and semantically unambiguous query.

Guidelines:
- Strip away conversational fluff ('can you tell me', 'I want to know').
- Add industry synonyms and related technical concepts.
- Focus on specific nouns, entities, error codes, metrics, or procedural keywords.
"""

    user_content = f"Original Question: {question}\nSuggested Focus from Grader: {suggested_focus}\nRewrite Iteration: {rewrite_count}"

    if llm is not None:
       try:
            import asyncio
            structured_llm = llm.with_structured_output(QueryRewriteOutput)
            
            # 5-second timer protection
            result: QueryRewriteOutput = await asyncio.wait_for(
                structured_llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_content),
                ]),
                timeout=5.0,
            )
            rewritten_query = result.rewritten_query
            search_terms = result.search_terms
            rationale = result.rationale
       except Exception as e:
            logger.warning(f"LLM query rewrite skipped or timed out ({str(e)}). Using heuristic query expansion.")
            rewritten_query = f"{question} details explanation summary"
            rationale = "Heuristic expansion with generic keywords."
    else:
        rewritten_query = f"{question} overview details"
        rationale = "Offline heuristic query expansion."

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "rewriter",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {
            "iteration": rewrite_count,
            "original_query": question,
            "rewritten_query": rewritten_query,
            "search_terms": search_terms,
            "rationale": rationale,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(f"--- [Node: Rewriter] Output: '{rewritten_query}' (Reason: {rationale}) ---")

    return {
        "rewritten_question": rewritten_query,
        "rewritten_query": rewritten_query,
        "rewrite_count": rewrite_count,
        "retry_count": rewrite_count,
        "node_steps": current_steps,
    }
