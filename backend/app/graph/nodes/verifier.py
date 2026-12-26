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
from backend.app.models.schemas import VerificationResult
from backend.app.rag.content_quality import usable_documents


async def verifier_node(state: GraphState) -> Dict[str, Any]:
    """
    Corrective RAG Verifier (Hallucination & Faithfulness Guardrail):
    Rigorously checks whether every single claim in the generated answer is strictly
    grounded in the retrieved documents. Returns faithfulness and hallucination metrics.
    """
    start_time = time.time()
    generation = state.get("generation", "")
    docs = usable_documents(state.get("graded_documents") or state.get("documents") or [])
    question = state["question"]

    logger.info(f"--- [Node: Verifier] Verifying factual grounding of answer ({len(generation)} chars) ---")

    if not docs or not generation:
        duration_ms = (time.time() - start_time) * 1000
        step_record = {
            "node_name": "verifier",
            "status": "completed",
            "duration_ms": round(duration_ms, 2),
            "details": {
                "is_grounded": False,
                "hallucination_score": 0.0,
                "faithfulness_score": 0.0,
                "reasoning": "No usable document text to ground the answer.",
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        current_steps = list(state.get("node_steps", []))
        current_steps.append(step_record)
        return {
            "verification": {
                "is_grounded": False,
                "hallucination_score": 0.0,
                "faithfulness_score": 0.0,
                "unsupported_claims": [],
                "reasoning": "Bypassed verification (no usable documents).",
            },
            "node_steps": current_steps,
        }

    llm = get_llm()
    verification_dict = _heuristic_verification(generation, docs)

    final_generation = generation

    if llm is not None:
        context_text = "\n\n".join(f"Chunk {i+1}: {d['content']}" for i, d in enumerate(docs))
        system_prompt = """You are an automated factual consistency and hallucination auditor for an enterprise AI system.
Evaluate the generated answer against the source chunks.

Check for:
1. Unsupported claims (claims made in the answer that do not appear in the source chunks).
2. Contradictions with the source chunks.
3. Extrapolations or fabricated numbers/dates/names.

Score:
- faithfulness_score (0.0 to 1.0): 1.0 means every claim is backed by context.
- hallucination_score (0.0 to 1.0): 1.0 means completely hallucinated.
- is_grounded: True if faithfulness >= 0.75 and no major contradictions.
"""

        user_content = f"User Question: {question}\n\nRetrieved Context:\n{context_text}\n\nGenerated Answer:\n{generation}"

    try:
            import asyncio
            structured_llm = llm.with_structured_output(VerificationResult)
            
            # 5 second timeout protection
            res: VerificationResult = await asyncio.wait_for(
                structured_llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_content),
                ]),
                timeout=5.0,
            )

            verification_dict = {
                "is_grounded": res.is_grounded,
                "hallucination_score": res.hallucination_score,
                "faithfulness_score": res.faithfulness_score,
                "unsupported_claims": res.unsupported_claims,
                "reasoning": res.reasoning,
            }

            if not res.is_grounded and res.corrected_answer:
                logger.warning("Verifier detected hallucination. Applying corrected answer.")
                final_generation = res.corrected_answer

    except Exception as e:
            logger.warning(f"LLM verification skipped or timed out ({str(e)}). Using heuristic verification.")
            verification_dict = _heuristic_verification(generation, docs)

    duration_ms = (time.time() - start_time) * 1000

    step_record = {
        "node_name": "verifier",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": verification_dict,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(
        f"--- [Node: Verifier] Finished. Grounded: {verification_dict['is_grounded']} (Faithfulness: {verification_dict['faithfulness_score']:.2f}) ---"
    )

    return {
        "generation": final_generation,
        "verification": verification_dict,
        "node_steps": current_steps,
    }


def _heuristic_verification(generation: str, docs: list) -> dict:
    import re

    gen_tokens = set(re.findall(r"\b\w{4,}\b", (generation or "").lower()))
    ctx = " ".join((d.get("content") or "") for d in docs)
    ctx_tokens = set(re.findall(r"\b\w{4,}\b", ctx.lower()))
    if not gen_tokens or not ctx_tokens:
        return {
            "is_grounded": False,
            "hallucination_score": 0.5,
            "faithfulness_score": 0.0,
            "unsupported_claims": [],
            "reasoning": "Heuristic verifier: no overlapping evidence between answer and source text.",
        }
    overlap = len(gen_tokens & ctx_tokens) / max(1, len(gen_tokens))
    faithfulness = round(min(1.0, overlap), 2)
    return {
        "is_grounded": faithfulness >= 0.75,
        "hallucination_score": round(1.0 - faithfulness, 2),
        "faithfulness_score": faithfulness,
        "unsupported_claims": [],
        "reasoning": f"Heuristic token overlap faithfulness={faithfulness:.2f}.",
    }
