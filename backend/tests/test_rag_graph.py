import asyncio
import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    import pytest
    asyncio_mark = pytest.mark.asyncio
except ImportError:
    # Fallback decorator when pytest is not installed
    def asyncio_mark(fn):
        return fn

from backend.app.graph.workflow import crag_graph
from backend.app.graph.edges import route_after_analyzer, route_after_grader


@asyncio_mark
async def test_direct_chat_flow():
    """
    Verifies that conversational queries route through direct_answer and finish without retrieval.
    """
    initial_state = {
        "question": "Hello, how are you today?",
        "rewritten_question": None,
        "chat_history": [],
        "document_ids": None,
        "intent": None,
        "intent_confidence": None,
        "intent_reasoning": None,
        "documents": [],
        "graded_documents": [],
        "retrieval_quality": None,
        "rewrite_count": 0,
        "suggested_rewrite_focus": None,
        "generation": None,
        "citations": [],
        "verification": None,
        "node_steps": [],
        "error": None,
    }

    result = await crag_graph.ainvoke(initial_state)

    assert result["generation"] is not None
    assert len(result["generation"]) > 0
    node_names = [step["node_name"] for step in result["node_steps"]]
    assert "analyzer" in node_names
    assert "direct_answer" in node_names
    assert "retriever" not in node_names
    print("[OK] test_direct_chat_flow passed")


@asyncio_mark
async def test_rag_search_flow():
    """
    Verifies that technical/document queries route to retriever, grader, generator, and verifier.
    """
    initial_state = {
        "question": "What is the hybrid search strategy using Reciprocal Rank Fusion?",
        "rewritten_question": None,
        "chat_history": [],
        "document_ids": None,
        "intent": None,
        "intent_confidence": None,
        "intent_reasoning": None,
        "documents": [],
        "graded_documents": [],
        "retrieval_quality": None,
        "rewrite_count": 0,
        "suggested_rewrite_focus": None,
        "generation": None,
        "citations": [],
        "verification": None,
        "node_steps": [],
        "error": None,
    }

    result = await crag_graph.ainvoke(initial_state)

    assert result["generation"] is not None
    node_names = [step["node_name"] for step in result["node_steps"]]
    assert "analyzer" in node_names
    assert "retriever" in node_names
    assert "grader" in node_names
    assert "generator" in node_names
    assert "verifier" in node_names
    assert "citation_checker" in node_names
    print("[OK] test_rag_search_flow passed")


def test_conditional_edges():
    # Test analyzer routing
    assert route_after_analyzer({"intent": "DIRECT_CHAT"}) == "direct_answer"
    assert route_after_analyzer({"intent": "RAG_SEARCH"}) == "retriever"

    # Test grader routing
    state_adequate = {"retrieval_quality": "ADEQUATE", "graded_documents": [{"content": "fact"}], "rewrite_count": 0}
    assert route_after_grader(state_adequate) == "generator"

    state_insufficient = {"retrieval_quality": "INSUFFICIENT", "graded_documents": [], "rewrite_count": 0}
    assert route_after_grader(state_insufficient) == "rewriter"

    state_max_rewrites = {"retrieval_quality": "INSUFFICIENT", "graded_documents": [], "rewrite_count": 2}
    assert route_after_grader(state_max_rewrites) == "generator"
    print("[OK] test_conditional_edges passed")


if __name__ == "__main__":
    print("Running CRAG LangGraph tests...")
    test_conditional_edges()
    asyncio.run(test_direct_chat_flow())
    asyncio.run(test_rag_search_flow())
    print("\nAll LangGraph CRAG tests passed successfully!")
