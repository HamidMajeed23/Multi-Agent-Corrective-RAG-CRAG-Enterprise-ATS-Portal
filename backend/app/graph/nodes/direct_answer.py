import time
from datetime import datetime, timezone
from typing import Any, Dict
try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    HumanMessage = None
    SystemMessage = None
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.services.llm import get_llm
from backend.app.graph.state import GraphState


async def direct_answer_node(state: GraphState) -> Dict[str, Any]:
    """
    Direct Conversation Node:
    Handles greetings, system capabilities, conversational pleasantries, and general dialogue
    without unnecessary document retrieval.
    """
    start_time = time.time()
    question = state["question"]
    logger.info(f"--- [Node: DirectAnswer] Generating direct conversational response ---")

    llm = get_llm()
    system_prompt = """You are an intelligent, polite, and helpful enterprise AI assistant specialized in Document Analysis & Multi-Agent Corrective RAG.
Respond conversationally, helpfully, and concisely to the user's greeting or general question.
Inform the user that they can upload documents (PDF, DOCX, TXT) and ask complex factual or multi-document questions anytime.
"""

    answer = ""
    if llm is not None:
        try:
            res = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=question),
            ])
            answer = res.content
        except Exception as e:
            logger.error(f"Error in direct answer generation: {str(e)}", exc_info=True)
            answer = "Hello! I am your Enterprise Multi-Agent CRAG Assistant. You can upload documents in the sidebar and ask me any questions about them."
    else:
        answer = (
            "Hello! I am your Enterprise Multi-Agent Corrective RAG Assistant. "
            "Upload documents (PDF, DOCX, TXT) to the system, and I will retrieve accurate, verified answers with citations."
        )

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "direct_answer",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": {"direct_response": True},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(f"--- [Node: DirectAnswer] Completed ---")

    return {
        "generation": answer,
        "citations": [],
        "node_steps": current_steps,
    }
