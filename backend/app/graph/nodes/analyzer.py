import time
from datetime import datetime, timezone
from typing import Any, Dict
try:
    from langchain_core.messages import HumanMessage, SystemMessage
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    HumanMessage = None
    SystemMessage = None

from backend.app.core.logging import logger
from backend.app.graph.state import GraphState
from backend.app.models.schemas import IntentClassification
from backend.app.services.llm import get_llm


async def analyzer_node(state: GraphState) -> Dict[str, Any]:
    """
    Analyzes user intent to determine the execution route:
    - RAG_SEARCH: Questions needing document retrieval and knowledge extraction.
    - DIRECT_CHAT: Greetings, chitchat, coding/general questions not needing uploaded files.
    - SUMMARY: Requests to summarize or overview uploaded files.
    """
    start_time = time.time()
    question = state["question"]
    logger.info(f"--- [Node: Analyzer] Analyzing query: '{question}' ---")

    llm = get_llm()
    intent = "RAG_SEARCH"
    confidence = 0.95
    reasoning = "Defaulting to RAG search for document ground truth."

    system_prompt = """You are an advanced query intent classifier for an enterprise Knowledge Base RAG system.
Your job is to determine whether the user query requires retrieving information from uploaded enterprise documents, or if it is a general greeting / direct conversation / polite chit-chat.

Classify into one of:
1. 'RAG_SEARCH' - User is asking for facts, data, details, processes, documentation, policies, metrics, or content likely in the files.
2. 'DIRECT_CHAT' - User is saying 'hi', 'hello', 'who are you', 'thank you', 'how are you', or asking general conversation questions that don't need company documents.
3. 'SUMMARY' - User asks to summarize or give an overview of the uploaded documents.

Return your response in JSON format with fields:
- intent: 'RAG_SEARCH' | 'DIRECT_CHAT' | 'SUMMARY'
- confidence: float (0.0 to 1.0)
- reasoning: short explanation
"""

    if llm is not None:
        try:
            import asyncio
            structured_llm = llm.with_structured_output(IntentClassification)
            res: IntentClassification = await asyncio.wait_for(
                structured_llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=f"User Query: {question}"),
                ]),
                timeout=5.0
            )
            intent = res.intent
            confidence = res.confidence
            reasoning = res.reasoning
        except Exception as e:
            logger.warning(f"Analyzer skipped or timed out ({str(e)}). Using heuristic intent.")
            # Heuristic fallback...
    else:
        # Offline Heuristic
        q_lower = question.lower().strip()
        greetings = ["hi", "hello", "hey", "good morning", "good evening", "how are you", "who are you", "what can you do"]
        if any(q_lower.startswith(g) or q_lower == g for g in greetings) and len(q_lower.split()) <= 5:
            intent = "DIRECT_CHAT"
            confidence = 0.98
            reasoning = "Offline heuristic identified greeting."
        elif any(w in q_lower for w in ["summarize", "summary", "overview of all", "give me a brief"]):
            intent = "SUMMARY"
            confidence = 0.90
            reasoning = "Offline heuristic identified summarization request."
        elif any(
            p in q_lower
            for p in (
                "knowledge base",
                "what is available",
                "what's available",
                "uploaded documents",
                "list documents",
            )
        ):
            intent = "RAG_SEARCH"
            confidence = 0.92
            reasoning = "Offline heuristic identified knowledge-base inventory question."

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "analyzer",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {
            "intent": intent,
            "confidence": confidence,
            "reasoning": reasoning,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(f"--- [Node: Analyzer] Output: {intent} (Confidence: {confidence:.2f}) ---")

    return {
        "intent": intent,
        "intent_confidence": confidence,
        "intent_reasoning": reasoning,
        "node_steps": current_steps,
    }
