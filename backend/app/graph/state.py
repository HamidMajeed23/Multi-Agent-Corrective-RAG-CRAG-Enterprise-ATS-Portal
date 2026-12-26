from typing import Any, Dict, List, Optional, TypedDict


class GraphState(TypedDict, total=False):
    """
    LangGraph state for the Corrective RAG (CRAG) multi-agent workflow.

    Assignment aliases are included alongside internal names:
    - rewritten_query  ↔ rewritten_question
    - answer           ↔ generation
    - retry_count      ↔ rewrite_count
    - relevance_score  ↔ aggregate relevance from graded docs
    """

    question: str
    rewritten_question: Optional[str]
    rewritten_query: Optional[str]
    chat_history: List[Dict[str, str]]
    document_ids: Optional[List[str]]

    # Intent Classification
    intent: Optional[str]
    intent_confidence: Optional[float]
    intent_reasoning: Optional[str]

    # Retrieval & Grading
    documents: List[Dict[str, Any]]
    graded_documents: List[Dict[str, Any]]
    retrieval_quality: Optional[str]
    relevance_score: Optional[float]
    rewrite_count: int
    retry_count: int
    suggested_rewrite_focus: Optional[str]

    # Generation & Grounding Verification
    generation: Optional[str]
    answer: Optional[str]
    citations: List[Dict[str, Any]]
    verification: Optional[Dict[str, Any]]
    citation_check: Optional[Dict[str, Any]]

    # Execution Trace
    node_steps: List[Dict[str, Any]]
    error: Optional[str]
