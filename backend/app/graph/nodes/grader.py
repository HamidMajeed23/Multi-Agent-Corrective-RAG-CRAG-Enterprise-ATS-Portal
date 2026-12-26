import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Dict, List
try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    HumanMessage = None
    SystemMessage = None
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.services.llm import get_llm
from backend.app.graph.state import GraphState
from backend.app.graph.edges import rewrite_attempts
from backend.app.models.schemas import GraderBatchResult, DocumentRelevanceGrade
from backend.app.rag.content_quality import is_unusable_chunk, usable_documents


async def grader_node(state: GraphState) -> Dict[str, Any]:
    """
    Corrective RAG Grader:
    Evaluates retrieved chunks against the user question to filter out noise,
    irrelevant chunks, and decides if retrieval is ADEQUATE or INSUFFICIENT (triggering rewrite).
    """
    start_time = time.time()
    question = state["question"]
    documents = usable_documents(state.get("documents", []))
    logger.info(f"--- [Node: Grader] Evaluating relevance of {len(documents)} document chunks ---")

    if not documents:
        logger.info("--- [Node: Grader] No documents found in retrieval ---")
        duration_ms = (time.time() - start_time) * 1000
        step_record = {
            "node_name": "grader",
            "status": "completed",
            "duration_ms": round(duration_ms, 2),
            "details": {
                "overall_quality": "INSUFFICIENT",
                "relevant_count": 0,
                "total_evaluated": 0,
                "reasoning": "No documents retrieved.",
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        current_steps = list(state.get("node_steps", []))
        current_steps.append(step_record)
        return {
            "graded_documents": [],
            "retrieval_quality": "INSUFFICIENT",
            "suggested_rewrite_focus": "broaden search terms",
            "rewrite_count": int(state.get("rewrite_count") or 0),
            "retry_count": int(state.get("retry_count") or state.get("rewrite_count") or 0),
            "node_steps": current_steps,
        }

    llm = get_llm()
    relevant_docs: List[Dict[str, Any]] = []
    overall_quality = "ADEQUATE"
    suggested_focus = None

    if llm is not None:
        system_prompt = """You are a rigorous document relevance evaluator for an enterprise CRAG system.
Evaluate the candidate text chunks against the user's question.
For each chunk:
1. Determine if it contains facts, context, or information directly relevant to answering the question.
2. Assign a relevance_score between 0.0 and 1.0.
3. Mark is_relevant as True if score >= 0.65, else False.

Classify overall_quality as:
- 'ADEQUATE' if at least one strong relevant chunk exists.
- 'PARTIAL' if weak/partial information exists.
- 'INSUFFICIENT' if none of the chunks are relevant and a query rewrite is needed.
"""
        chunks_summary = "\n\n".join(
            f"--- CHUNK ID: {doc.get('chunk_id', idx)} ---\nSource: {doc.get('document_name')}\nContent: {doc['content']}"
            for idx, doc in enumerate(documents)
        )

        user_content = f"User Question: {question}\n\nCandidate Chunks:\n{chunks_summary}"

        try:
            import asyncio
            structured_llm = llm.with_structured_output(GraderBatchResult)
            
            # 5 second timeout taake backend kabhi hang na ho
            grade_result: GraderBatchResult = await asyncio.wait_for(
                structured_llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_content),
                ]),
                timeout=5.0
            )

            grade_map = {g.chunk_id: g for g in grade_result.grades}

            for idx, doc in enumerate(documents):
                cid = doc.get("chunk_id", str(idx))
                grade = grade_map.get(cid)
                if grade and grade.is_relevant:
                    doc_copy = dict(doc)
                    doc_copy["relevance_grade"] = grade.relevance_score
                    doc_copy["grade_reasoning"] = grade.reasoning
                    relevant_docs.append(doc_copy)

            overall_quality = grade_result.overall_quality
            suggested_focus = grade_result.suggested_rewrite_focus

        except Exception as e:
            logger.warning(f"LLM grading skipped or timed out ({str(e)}). Using fast heuristic grader.")
            relevant_docs = _heuristic_grade(question, documents)
            overall_quality = "ADEQUATE" if len(relevant_docs) > 0 else "INSUFFICIENT"
    else:
        relevant_docs = _heuristic_grade(question, documents)
        overall_quality = "ADEQUATE" if len(relevant_docs) > 0 else "INSUFFICIENT"

    # Always keep retrieved context for the generator. Rewrite is only for empty retrieval.
    if documents and not relevant_docs:
        relevant_docs = list(documents)
        overall_quality = "PARTIAL"
    elif relevant_docs:
        overall_quality = "ADEQUATE" if overall_quality == "INSUFFICIENT" else overall_quality
    elif not documents:
        overall_quality = "INSUFFICIENT"

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "grader",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {
            "overall_quality": overall_quality,
            "relevant_count": len(relevant_docs),
            "total_evaluated": len(documents),
            "suggested_rewrite_focus": suggested_focus,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(
        f"--- [Node: Grader] Finished. Quality: {overall_quality}, Relevant: {len(relevant_docs)}/{len(documents)} ---"
    )

    relevance_score = None
    if relevant_docs:
        scores = [
            float(d.get("relevance_grade") or d.get("rerank_score") or d.get("score") or 0.0)
            for d in relevant_docs
        ]
        relevance_score = sum(scores) / max(1, len(scores))

    return {
        "graded_documents": relevant_docs,
        "retrieval_quality": overall_quality,
        "relevance_score": relevance_score,
        "suggested_rewrite_focus": suggested_focus,
        "rewrite_count": int(state.get("rewrite_count") or 0),
        "retry_count": int(state.get("retry_count") or state.get("rewrite_count") or 0),
        "node_steps": current_steps,
    }


def _heuristic_grade(question: str, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    import re
    # Extract meaningful tokens (2+ chars), excluding common English & Roman Urdu filler words
    raw_tokens = set(re.findall(r"\b\w{2,}\b", question.lower()))
    stopwords = {
        "the", "is", "in", "at", "of", "to", "for", "and", "or", "on", "with", "as", "by", "that", "this",
        "it", "from", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did",
        "what", "when", "where", "which", "who", "whom", "whose", "why", "how", "tell", "explain", "describe",
        "kya", "hai", "hain", "ho", "tha", "thi", "the", "ka", "ke", "ki", "ko", "se", "par", "me", "mein",
        "aur", "ya", "yaan", "lekin", "magar", "agar", "toh", "to", "na", "nahi", "nahin", "kahan", "kab",
        "batao", "batayein", "karo", "kijiye", "baare", "mutalliq", "about", "please"
    }
    q_words = raw_tokens - stopwords
    if not q_words:
        q_words = raw_tokens

    relevant = []
    for doc in documents:
        content_lower = doc["content"].lower()
        if is_unusable_chunk(doc.get("content") or ""):
            continue
        matches = sum(1 for w in q_words if w in content_lower)
        # Check partial subword matches
        sub_matches = sum(1 for w in q_words if any(w in cw or cw in w for cw in content_lower.split() if len(cw) > 3))
        total_matched = max(matches, sub_matches)

        score = total_matched / max(1, len(q_words)) if q_words else 0.5
        if score > 0.05 or total_matched > 0 or not q_words or doc.get("rrf_score", 0) > 0.01:
            doc_copy = dict(doc)
            doc_copy["relevance_grade"] = max(0.5, score)
            doc_copy["grade_reasoning"] = f"Relevant context matched {total_matched} key query terms."
            relevant.append(doc_copy)

    # If all docs had low heuristic score but documents exist, preserve top candidates to avoid false refusal
    if not relevant and documents:
        for doc in documents[:2]:
            doc_copy = dict(doc)
            doc_copy["relevance_grade"] = 0.5
            doc_copy["grade_reasoning"] = "Candidate retrieved from hybrid search context."
            relevant.append(doc_copy)

    return relevant
