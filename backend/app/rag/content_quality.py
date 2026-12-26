"""Helpers to detect empty / scanned-PDF placeholder chunks that must not be treated as knowledge."""

from typing import Any, Dict, Iterable, List

UNUSABLE_MARKERS = (
    "[Scanned / Empty PDF Document - No Extractable Text]",
    "No Extractable Text",
)

_INVENTORY_PHRASES = (
    "knowledge base",
    "what is available",
    "what's available",
    "what are available",
    "which documents",
    "what documents",
    "list documents",
    "list the documents",
    "uploaded documents",
    "uploaded files",
    "what files",
    "what's in the",
    "what is in the",
)


def is_unusable_chunk(content: str) -> bool:
    text = (content or "").strip()
    if not text:
        return True
    lowered = text.lower()
    return any(marker.lower() in lowered for marker in UNUSABLE_MARKERS)


def usable_documents(documents: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [doc for doc in documents if not is_unusable_chunk(doc.get("content") or "")]


def is_inventory_question(question: str) -> bool:
    q = (question or "").lower()
    return any(phrase in q for phrase in _INVENTORY_PHRASES)
