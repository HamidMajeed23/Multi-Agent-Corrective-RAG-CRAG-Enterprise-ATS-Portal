import asyncio
from typing import Any, Dict, List, Optional
from backend.app.core.config import settings
from backend.app.core.logging import logger


class CrossEncoderReranker:
    """
    Reranks candidate retrieved chunks using a neural Cross-Encoder model.
    Trims context to the highest quality top N chunks for generation.
    Loads the neural model with safety timeouts so queries are never blocked.
    """

    def __init__(self):
        self.model_name = settings.RERANKER_MODEL
        self.top_n = settings.RERANK_TOP_N
        self.model = None
        self._is_loaded = False
        self._load_attempted = False

    def _load_model_sync(self):
        try:
            from sentence_transformers import CrossEncoder
            self.model = CrossEncoder(self.model_name)
            logger.info(f"Loaded Cross-Encoder Reranker model: {self.model_name}")
            self._is_loaded = True
        except Exception as e:
            logger.warning(
                f"SentenceTransformers CrossEncoder not loaded ({str(e)}). Using fast heuristic reranker."
            )
            self.model = None

    def _fallback_score(self, query: str, text: str) -> float:
        """
        Lightweight fast reranking score using term match frequency and position weighting.
        """
        query_words = set(query.lower().split())
        if not query_words:
            return 0.5
        text_words = text.lower().split()
        match_count = sum(1 for w in query_words if w in text_words)
        coverage = match_count / max(1, len(query_words))
        early_bonus = 0.1 if any(w in text.lower()[:150] for w in query_words) else 0.0
        return min(1.0, coverage * 0.8 + early_bonus + 0.1)

    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = None,
    ) -> List[Dict[str, Any]]:
        if not documents:
            return []

        target_top_n = top_n or self.top_n

        logger.info(f"Reranking {len(documents)} candidate chunks for query: '{query[:60]}...'")

        # Try to load model once with a short timeout
        if not self._load_attempted:
            self._load_attempted = True
            try:
                await asyncio.wait_for(asyncio.to_thread(self._load_model_sync), timeout=3.0)
            except Exception:
                logger.info("Neural reranker load skipped/timed out; using fast heuristic reranker.")

        if self.model is not None:
            pairs = [[query, doc["content"]] for doc in documents]
            try:
                scores = await asyncio.to_thread(self.model.predict, pairs)
                scored_docs = []
                for doc, score in zip(documents, scores):
                    doc_copy = dict(doc)
                    doc_copy["rerank_score"] = float(score)
                    scored_docs.append(doc_copy)

                scored_docs.sort(key=lambda x: x["rerank_score"], reverse=True)
                return scored_docs[:target_top_n]
            except Exception as e:
                logger.error(f"Error during Cross-Encoder prediction: {str(e)}")

        # Fast Fallback scoring
        scored_docs = []
        for doc in documents:
            doc_copy = dict(doc)
            doc_copy["rerank_score"] = self._fallback_score(query, doc["content"])
            scored_docs.append(doc_copy)

        scored_docs.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored_docs[:target_top_n]


reranker = CrossEncoderReranker()
