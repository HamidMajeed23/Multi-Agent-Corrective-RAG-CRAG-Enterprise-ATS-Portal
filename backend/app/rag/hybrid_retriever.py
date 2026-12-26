import math
import re
from typing import Any, Dict, List, Optional
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.rag.vector_store import vector_store_service

try:
    from rank_bm25 import BM25Okapi
    HAS_BM25 = True
except ImportError:
    HAS_BM25 = False


class FallbackLexicalMatcher:
    def __init__(self, corpus: List[List[str]]):
        self.corpus = corpus

    def get_scores(self, query_tokens: List[str]) -> List[float]:
        q_set = set(query_tokens)
        scores = []
        for doc_tokens in self.corpus:
            if not doc_tokens:
                scores.append(0.0)
                continue
            matches = sum(1 for t in doc_tokens if t in q_set)
            scores.append(matches / max(1, math.sqrt(len(doc_tokens))))
        return scores


class HybridRetriever:
    """
    Hybrid Retriever combining Dense Semantic Search (Qdrant) with
    Sparse Lexical Search (BM25) using Reciprocal Rank Fusion (RRF).
    """

    def __init__(self):
        self.vector_store = vector_store_service
        self.k = settings.RRF_K
        self.dense_weight = settings.HYBRID_SEARCH_DENSE_WEIGHT
        self.sparse_weight = settings.HYBRID_SEARCH_SPARSE_WEIGHT

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return re.findall(r"\b\w+\b", text.lower())

    async def retrieve(
        self,
        query: str,
        top_k: int = settings.RETRIEVAL_TOP_K,
        document_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        logger.info(f"Executing hybrid retrieval for query: '{query[:80]}...'")

        # 1. Fetch Dense Results
        dense_results = await self.vector_store.search_dense(
            query=query,
            limit=top_k * 2,
            document_ids=document_ids,
        )

        # 2. Fetch corpus candidates for BM25
        all_chunks = await self.vector_store.get_all_document_chunks(
            document_ids=document_ids,
            limit=2000,
        )

        sparse_results: List[Dict[str, Any]] = []

        if all_chunks:
            tokenized_corpus = [self._tokenize(c["content"]) for c in all_chunks]
            if HAS_BM25:
                bm25 = BM25Okapi(tokenized_corpus)
            else:
                bm25 = FallbackLexicalMatcher(tokenized_corpus)

            tokenized_query = self._tokenize(query)

            if tokenized_query:
                doc_scores = bm25.get_scores(tokenized_query)
                scored_docs = sorted(
                    [(idx, score) for idx, score in enumerate(doc_scores) if score > 0.0],
                    key=lambda x: x[1],
                    reverse=True,
                )

                for idx, score in scored_docs[: top_k * 2]:
                    chunk_data = dict(all_chunks[idx])
                    chunk_data["score"] = float(score)
                    sparse_results.append(chunk_data)

        # 3. Reciprocal Rank Fusion (RRF)
        rrf_scores: Dict[str, float] = {}
        chunks_map: Dict[str, Dict[str, Any]] = {}

        # Add Dense Ranks
        for rank, item in enumerate(dense_results):
            cid = item["chunk_id"]
            chunks_map[cid] = item
            score_contrib = self.dense_weight * (1.0 / (self.k + (rank + 1)))
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + score_contrib

        # Add Sparse Ranks
        for rank, item in enumerate(sparse_results):
            cid = item["chunk_id"]
            if cid not in chunks_map:
                chunks_map[cid] = item
            score_contrib = self.sparse_weight * (1.0 / (self.k + (rank + 1)))
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + score_contrib

        sorted_chunk_ids = sorted(
            rrf_scores.keys(),
            key=lambda cid: rrf_scores[cid],
            reverse=True,
        )

        final_retrieved = []
        for cid in sorted_chunk_ids[:top_k]:
            item = dict(chunks_map[cid])
            item["rrf_score"] = rrf_scores[cid]
            item["retrieval_method"] = "hybrid_rrf"
            final_retrieved.append(item)

        logger.info(f"Hybrid retrieval finished. Returned {len(final_retrieved)} top candidate chunks.")
        if not final_retrieved and all_chunks:
            logger.warning("Hybrid fusion empty; returning corpus chunks as fallback.")
            return all_chunks[:top_k]
        if not final_retrieved and document_ids:
            logger.warning("No chunks for selected document_ids; retrying without filter.")
            return await self.retrieve(query, top_k=top_k, document_ids=None)
        return final_retrieved


hybrid_retriever = HybridRetriever()
