import hashlib
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.app.core.logging import logger
from backend.app.graph.state import GraphState
from backend.app.rag.content_quality import is_unusable_chunk


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _content_fingerprint(text: str) -> str:
    return hashlib.md5(_normalize(text).encode("utf-8")).hexdigest()


def optimize_context_documents(
    documents: List[Dict[str, Any]],
    max_chars: int,
) -> List[Dict[str, Any]]:
    """
    Remove near-duplicate chunks and enforce a total context character budget.
    """
    if not documents:
        return []

    seen = set()
    deduped: List[Dict[str, Any]] = []
    for doc in documents:
        content = doc.get("content") or ""
        if not content.strip() or is_unusable_chunk(content):
            continue
        fp = _content_fingerprint(content)
        if fp in seen:
            continue
        seen.add(fp)
        deduped.append(doc)

    # Prefer higher relevance / rerank scores first
    def _score(d: Dict[str, Any]) -> float:
        for key in ("relevance_grade", "rerank_score", "score"):
            val = d.get(key)
            if isinstance(val, (int, float)):
                return float(val)
        return 0.0

    ranked = sorted(deduped, key=_score, reverse=True)
    selected: List[Dict[str, Any]] = []
    used = 0
    for doc in ranked:
        content = doc.get("content") or ""
        if selected and used + len(content) > max_chars:
            continue
        selected.append(doc)
        used += len(content)
        if used >= max_chars:
            break

    return selected


async def citation_checker_node(state: GraphState) -> Dict[str, Any]:
    """
    Citation Checker:
    Validates that every citation references a retrieved document chunk and that
    inline [Doc: name, Page: N] markers map to available sources. Unsupported
    citations are dropped; unsupported claim flags are recorded.
    """
    start_time = time.time()
    generation = state.get("generation") or state.get("answer") or ""
    citations: List[Dict[str, Any]] = list(state.get("citations") or [])
    docs = state.get("graded_documents") or state.get("documents") or []

    logger.info(f"--- [Node: CitationChecker] Validating {len(citations)} citations ---")

    known_keys = set()
    for d in docs:
        name = (d.get("document_name") or "").strip().lower()
        page = str(d.get("page", 1))
        known_keys.add((name, page))
        known_keys.add((name, "*"))

    valid_citations: List[Dict[str, Any]] = []
    invalid_citations: List[Dict[str, Any]] = []

    for cite in citations:
        name = (cite.get("document_name") or "").strip().lower()
        page = str(cite.get("page", 1))
        if (name, page) in known_keys or (name, "*") in known_keys or not docs:
            valid_citations.append(cite)
        else:
            invalid_citations.append(cite)

    # Validate inline citation markers in the answer text
    inline_pattern = re.compile(
        r"\[Doc:\s*([^,\]]+)\s*,\s*Page:\s*(\d+)\]",
        re.IGNORECASE,
    )
    unsupported_inline: List[str] = []
    cleaned_generation = generation
    for match in inline_pattern.finditer(generation or ""):
        name = match.group(1).strip().lower()
        page = match.group(2).strip()
        if (name, page) not in known_keys and (name, "*") not in known_keys and docs:
            unsupported_inline.append(match.group(0))
            cleaned_generation = cleaned_generation.replace(match.group(0), "").strip()

    # If citations were claimed but none validate against docs, clear them
    if docs and citations and not valid_citations:
        cleaned_generation = (
            cleaned_generation
            + "\n\n_Note: Some citations could not be verified against retrieved sources._"
        )

    citation_check = {
        "valid_count": len(valid_citations),
        "invalid_count": len(invalid_citations) + len(unsupported_inline),
        "invalid_citations": [
            {"document_name": c.get("document_name"), "page": c.get("page")}
            for c in invalid_citations
        ],
        "unsupported_inline": unsupported_inline,
        "passed": len(invalid_citations) == 0 and len(unsupported_inline) == 0,
    }

    duration_ms = (time.time() - start_time) * 1000
    step_record = {
        "node_name": "citation_checker",
        "status": "completed",
        "duration_ms": round(duration_ms, 2),
        "details": citation_check,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    current_steps = list(state.get("node_steps", []))
    current_steps.append(step_record)

    logger.info(
        f"--- [Node: CitationChecker] valid={citation_check['valid_count']} "
        f"invalid={citation_check['invalid_count']} ---"
    )

    return {
        "generation": cleaned_generation,
        "answer": cleaned_generation,
        "citations": valid_citations,
        "citation_check": citation_check,
        "node_steps": current_steps,
    }
