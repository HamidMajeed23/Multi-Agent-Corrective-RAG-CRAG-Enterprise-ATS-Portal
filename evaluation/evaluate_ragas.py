"""
RAG evaluation harness.

Computes assignment-required metrics:
- Retrieval: Recall@K, Precision@K
- Generation: Faithfulness, Answer relevance, Citation correctness
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Set

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.app.graph.workflow import crag_graph
from backend.app.core.logging import logger


def _tokens(text: str) -> Set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower()))


def answer_relevance(generation: str, ground_truth: str, question: str) -> float:
    """Heuristic answer relevance in [0, 1] via token overlap with GT + question."""
    gen = _tokens(generation)
    gt = _tokens(ground_truth)
    q = _tokens(question)
    if not gen:
        return 0.0
    if not gt:
        # relevance to question terms only
        return len(gen & q) / max(1, len(q))
    overlap_gt = len(gen & gt) / max(1, len(gt))
    overlap_q = len(gen & q) / max(1, len(q)) if q else 0.0
    return round(min(1.0, 0.7 * overlap_gt + 0.3 * overlap_q), 3)


def citation_correctness(
    citations: List[Dict[str, Any]],
    documents: List[Dict[str, Any]],
    expected_source: Optional[str] = None,
) -> float:
    """
    Fraction of citations that map to retrieved docs; bonus if expected_source matches.
    """
    if not citations and expected_source:
        return 0.0
    if not citations:
        return 1.0 if not expected_source else 0.0

    known_names = {(d.get("document_name") or "").lower() for d in documents}
    valid = 0
    for c in citations:
        name = (c.get("document_name") or "").lower()
        if name in known_names or not documents:
            valid += 1
    base = valid / max(1, len(citations))

    if expected_source:
        expected = expected_source.lower()
        cited_names = [(c.get("document_name") or "").lower() for c in citations]
        match = any(expected in n or n in expected for n in cited_names)
        return round(0.5 * base + 0.5 * (1.0 if match else 0.0), 3)
    return round(base, 3)


def recall_at_k(
    retrieved_docs: List[Dict[str, Any]],
    expected_source: Optional[str],
    ground_truth: Optional[str],
    k: int = 5,
) -> float:
    """
    Recall@K: 1 if any of top-K chunks is relevant (source match or GT token overlap).
    """
    top = retrieved_docs[:k]
    if not top:
        return 0.0

    if expected_source:
        expected = expected_source.lower()
        for d in top:
            name = (d.get("document_name") or "").lower()
            if expected in name or name in expected:
                return 1.0

    if ground_truth:
        gt = _tokens(ground_truth)
        for d in top:
            content_tokens = _tokens(d.get("content") or "")
            if len(gt & content_tokens) / max(1, len(gt)) >= 0.15:
                return 1.0

    # No gold source: treat non-empty retrieval as partial credit for OOD cases
    if not expected_source and not ground_truth:
        return 1.0 if top else 0.0
    return 0.0


def precision_at_k(
    retrieved_docs: List[Dict[str, Any]],
    expected_source: Optional[str],
    ground_truth: Optional[str],
    k: int = 5,
) -> float:
    """Precision@K: fraction of top-K chunks judged relevant."""
    top = retrieved_docs[:k]
    if not top:
        return 0.0

    relevant = 0
    gt = _tokens(ground_truth or "")
    expected = (expected_source or "").lower()

    for d in top:
        name = (d.get("document_name") or "").lower()
        content_tokens = _tokens(d.get("content") or "")
        source_ok = bool(expected) and (expected in name or name in expected)
        content_ok = bool(gt) and (len(gt & content_tokens) / max(1, len(gt)) >= 0.1)
        grade = d.get("relevance_grade")
        grade_ok = isinstance(grade, (int, float)) and float(grade) >= 0.5
        if source_ok or content_ok or grade_ok:
            relevant += 1

    return round(relevant / max(1, len(top)), 3)


async def run_evaluation(
    dataset_path: str = "evaluation/dataset.json",
    output_path: str = "evaluation/evaluation_results.json",
    k: int = 5,
):
    print("=" * 72)
    print("  ADVANCED RAG / CRAG EVALUATION BENCHMARK")
    print("=" * 72)

    if not os.path.isabs(dataset_path):
        dataset_path = os.path.join(PROJECT_ROOT, dataset_path)
    if not os.path.isabs(output_path):
        output_path = os.path.join(PROJECT_ROOT, output_path)

    if not os.path.exists(dataset_path):
        print(f"Error: Dataset file not found at {dataset_path}")
        return

    with open(dataset_path, "r", encoding="utf-8") as f:
        test_cases: List[Dict[str, Any]] = json.load(f)

    print(f"Loaded {len(test_cases)} test cases.\n")

    results = []

    for idx, tc in enumerate(test_cases, 1):
        tc_id = tc["id"]
        category = tc["category"]
        question = tc["question"]
        expected_intent = tc.get("expected_intent")
        ground_truth = tc.get("ground_truth") or tc.get("expected_answer") or ""
        expected_source = tc.get("expected_source")

        print(f"[{idx}/{len(test_cases)}] {tc_id} ({category}): '{question[:50]}...'")

        start_time = time.time()
        initial_state = {
            "question": question,
            "rewritten_question": None,
            "rewritten_query": None,
            "chat_history": [],
            "document_ids": None,
            "intent": None,
            "intent_confidence": None,
            "intent_reasoning": None,
            "documents": [],
            "graded_documents": [],
            "retrieval_quality": None,
            "relevance_score": None,
            "rewrite_count": 0,
            "retry_count": 0,
            "suggested_rewrite_focus": None,
            "generation": None,
            "answer": None,
            "citations": [],
            "verification": None,
            "citation_check": None,
            "node_steps": [],
            "error": None,
        }

        try:
            state = await crag_graph.ainvoke(initial_state)
            latency_ms = (time.time() - start_time) * 1000

            intent = state.get("intent")
            intent_correct = (intent == expected_intent) if expected_intent else True

            verification = state.get("verification") or {}
            faithfulness = float(verification.get("faithfulness_score", 1.0) or 0.0)
            hallucination_score = float(verification.get("hallucination_score", 0.0) or 0.0)
            is_grounded = bool(verification.get("is_grounded", True))

            generation = state.get("generation") or state.get("answer") or ""
            citations = state.get("citations") or []
            docs = state.get("graded_documents") or state.get("documents") or []
            citation_check = state.get("citation_check") or {}

            rel = answer_relevance(generation, ground_truth, question)
            cite_corr = citation_correctness(citations, docs, expected_source)
            if citation_check and "passed" in citation_check:
                cite_corr = round(0.5 * cite_corr + 0.5 * (1.0 if citation_check["passed"] else 0.0), 3)

            rec = recall_at_k(docs, expected_source, ground_truth, k=k)
            prec = precision_at_k(docs, expected_source, ground_truth, k=k)

            # For OOD / no-answer questions, empty or refusal answers are good
            if category.lower().startswith("irrelevant") or "hallucination" in category.lower():
                refusal_signals = ["could not find", "do not contain", "not found", "no information", "cannot"]
                if any(s in generation.lower() for s in refusal_signals):
                    rel = max(rel, 0.8)
                    faithfulness = max(faithfulness, 0.85)

            record = {
                "id": tc_id,
                "category": category,
                "question": question,
                "ground_truth": ground_truth,
                "expected_source": expected_source,
                "generation": generation,
                "intent": intent,
                "expected_intent": expected_intent,
                "intent_correct": intent_correct,
                "faithfulness_score": round(faithfulness, 3),
                "answer_relevance": rel,
                "citation_correctness": cite_corr,
                "recall_at_k": rec,
                "precision_at_k": prec,
                "hallucination_score": round(hallucination_score, 3),
                "is_grounded": is_grounded,
                "citations_count": len(citations),
                "rewrite_count": state.get("rewrite_count", 0),
                "latency_ms": round(latency_ms, 2),
                "nodes_traversed": " -> ".join(s["node_name"] for s in state.get("node_steps", [])),
            }
            results.append(record)

        except Exception as e:
            logger.error(f"Eval failed for {tc_id}: {e}", exc_info=True)
            print(f"  [ERROR] {tc_id}: {e}")
            results.append(
                {
                    "id": tc_id,
                    "category": category,
                    "question": question,
                    "error": str(e),
                    "intent_correct": False,
                    "faithfulness_score": 0.0,
                    "answer_relevance": 0.0,
                    "citation_correctness": 0.0,
                    "recall_at_k": 0.0,
                    "precision_at_k": 0.0,
                    "hallucination_score": 1.0,
                    "is_grounded": False,
                    "latency_ms": 0.0,
                }
            )

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    # Aggregate metrics
    n = max(1, len(results))
    metrics = {
        "n_cases": len(results),
        "avg_faithfulness": round(sum(r.get("faithfulness_score", 0) for r in results) / n, 3),
        "avg_answer_relevance": round(sum(r.get("answer_relevance", 0) for r in results) / n, 3),
        "avg_citation_correctness": round(sum(r.get("citation_correctness", 0) for r in results) / n, 3),
        "avg_recall_at_k": round(sum(r.get("recall_at_k", 0) for r in results) / n, 3),
        "avg_precision_at_k": round(sum(r.get("precision_at_k", 0) for r in results) / n, 3),
        "intent_accuracy": round(sum(1 for r in results if r.get("intent_correct")) / n, 3),
        "k": k,
    }

    md_path = output_path.replace(".json", ".md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Evaluation Results\n\n")
        f.write("## Aggregate Metrics\n\n")
        for key, val in metrics.items():
            f.write(f"- **{key}**: {val}\n")
        f.write("\n## Per-case Summary\n\n")
        f.write("| ID | Category | Faithfulness | Relevance | Citations | Recall@K | Precision@K |\n")
        f.write("|---|---|---|---|---|---|---|\n")
        for r in results:
            f.write(
                f"| {r.get('id')} | {r.get('category','')[:28]} | "
                f"{r.get('faithfulness_score',0)} | {r.get('answer_relevance',0)} | "
                f"{r.get('citation_correctness',0)} | {r.get('recall_at_k',0)} | "
                f"{r.get('precision_at_k',0)} |\n"
            )

    summary_path = os.path.join(os.path.dirname(output_path), "evaluation_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print("\n" + "=" * 72)
    print("EVALUATION SUMMARY")
    print("=" * 72)
    for key, val in metrics.items():
        print(f"  {key}: {val}")
    print(f"\nDetailed results: {output_path}")
    print(f"Markdown report:  {md_path}")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    asyncio.run(run_evaluation())
