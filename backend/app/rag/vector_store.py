import math
import uuid
from typing import Any, Dict, List, Optional
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.rag.embeddings import EmbeddingFactory

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models as qmodels
    HAS_QDRANT = True
except ImportError:
    HAS_QDRANT = False
    QdrantClient = None
    qmodels = None


class InMemoryVectorFallback:
    """
    In-memory vector store fallback when qdrant-client package is not yet installed.
    """

    def __init__(self):
        self.points: Dict[str, Dict[str, Any]] = {}

    def upsert(self, collection_name: str, points: List[Any]):
        for p in points:
            self.points[p.id] = {
                "id": p.id,
                "vector": p.vector,
                "payload": p.payload,
            }

    def search(self, collection_name: str, query_vector: List[float], limit: int = 10, **kwargs):
        class Hit:
            def __init__(self, id, score, payload):
                self.id = id
                self.score = score
                self.payload = payload

        hits = []
        for pid, data in self.points.items():
            vec = data["vector"]
            # Cosine similarity
            dot = sum(a * b for a, b in zip(query_vector, vec))
            norm_a = math.sqrt(sum(a * a for a in query_vector))
            norm_b = math.sqrt(sum(b * b for b in vec))
            score = dot / (norm_a * norm_b) if (norm_a * norm_b) > 0 else 0.0
            hits.append(Hit(pid, score, data["payload"]))

        hits.sort(key=lambda x: x.score, reverse=True)
        return hits[:limit]

    def scroll(self, collection_name: str, limit: int = 1000, **kwargs):
        class Point:
            def __init__(self, id, payload):
                self.id = id
                self.payload = payload

        points = [Point(pid, data["payload"]) for pid, data in self.points.items()]
        return points[:limit], None

    def delete(self, collection_name: str, points_selector: Any = None):
        self.points.clear()


class DiskVectorFallback(InMemoryVectorFallback):
    """
    Simple disk-backed vector store fallback that persists points to a JSON file
    under `settings.LOCAL_QDRANT_PATH` so local runs have persistence without
    requiring the qdrant-client package.
    """

    def __init__(self, storage_path: Optional[str] = None, collection_name: Optional[str] = None):
        super().__init__()
        self.storage_path = storage_path or getattr(settings, "LOCAL_QDRANT_PATH", "./qdrant_storage")
        self.collection_name = collection_name or getattr(settings, "QDRANT_COLLECTION_NAME", "enterprise_knowledge_base")
        self.file_path = None
        try:
            import json
            from pathlib import Path

            Path(self.storage_path).mkdir(parents=True, exist_ok=True)
            coll_dir = Path(self.storage_path) / self.collection_name
            coll_dir.mkdir(parents=True, exist_ok=True)
            self.file_path = coll_dir / "points.json"
            if self.file_path.exists():
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for pid, item in data.items():
                        self.points[pid] = item
        except Exception:
            # Fall back to in-memory only
            self.file_path = None

    def _persist(self):
        if not self.file_path:
            return
        try:
            import json
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.points, f, ensure_ascii=False)
        except Exception:
            pass

    def upsert(self, collection_name: str, points: List[Any]):
        for p in points:
            self.points[p.id] = {
                "id": p.id,
                "vector": p.vector,
                "payload": p.payload,
            }
        self._persist()

    def delete(self, collection_name: str, points_selector: Any = None):
        self.points.clear()
        self._persist()


class QdrantVectorStoreService:
    """
    Production interface for Qdrant Vector Store with automatic collection
    creation, payload indexing, batch vector ingestion, and metadata filtering.
    """

    def __init__(self):
        self.collection_name = settings.QDRANT_COLLECTION_NAME
        self.embedding_fn = EmbeddingFactory.get_embeddings()
        self._init_client()
        self._ensure_collection()

    def _init_client(self):
        if not HAS_QDRANT:
            logger.warning("qdrant-client not installed. Using InMemoryVectorFallback.")
            # Prefer disk-backed fallback if local storage is enabled for persistence
            if getattr(settings, "USE_LOCAL_QDRANT_STORAGE", False):
                try:
                    self.client = DiskVectorFallback(storage_path=getattr(settings, "LOCAL_QDRANT_PATH", "./qdrant_storage"), collection_name=self.collection_name)
                    logger.info(f"Using disk-backed vector fallback at {getattr(settings, 'LOCAL_QDRANT_PATH', './qdrant_storage')}")
                except Exception:
                    self.client = InMemoryVectorFallback()
            else:
                self.client = InMemoryVectorFallback()
            return

        try:
            qdrant_url = getattr(settings, "QDRANT_URL", None)
            prefer_grpc = getattr(settings, "QDRANT_PREFER_GRPC", False)
            if qdrant_url:
                self.client = QdrantClient(
                    url=qdrant_url,
                    api_key=settings.QDRANT_API_KEY if getattr(settings, "QDRANT_API_KEY", None) else None,
                    prefer_grpc=prefer_grpc,
                )
            elif getattr(settings, "USE_LOCAL_QDRANT_STORAGE", False):
                self.client = QdrantClient(path=getattr(settings, "LOCAL_QDRANT_PATH", ":memory:"))
            else:
                self.client = QdrantClient(
                    host=getattr(settings, "QDRANT_HOST", "127.0.0.1"),
                    port=getattr(settings, "QDRANT_PORT", 6333),
                    api_key=settings.QDRANT_API_KEY if getattr(settings, "QDRANT_API_KEY", None) else None,
                    prefer_grpc=prefer_grpc,
                    timeout=10,
                )
            logger.info(f"Connected to Qdrant Vector Store (Collection: {self.collection_name})")
        except Exception as e:
            logger.warning(f"Could not connect to Qdrant host ({str(e)}), falling back to in-memory Qdrant instance.")
            try:
                self.client = QdrantClient(location=":memory:")
            except Exception:
                self.client = InMemoryVectorFallback()

    def _ensure_collection(self):
        if not HAS_QDRANT or isinstance(self.client, InMemoryVectorFallback):
            return

        try:
            collections = self.client.get_collections().collections
            exists = any(c.name == self.collection_name for c in collections)
            if exists:
                # Recreate if embedding dimension changed (e.g. OpenAI 1536 -> HF 384)
                try:
                    info = self.client.get_collection(self.collection_name)
                    current_size = None
                    params = getattr(getattr(info, "config", None), "params", None)
                    vectors = getattr(params, "vectors", None) if params else None
                    if vectors is not None:
                        current_size = getattr(vectors, "size", None)
                        if current_size is None and isinstance(vectors, dict):
                            current_size = vectors.get("size")
                    if current_size is not None and int(current_size) != int(settings.EMBEDDING_DIM):
                        logger.warning(
                            f"Collection dim {current_size} != EMBEDDING_DIM {settings.EMBEDDING_DIM}; recreating."
                        )
                        self.client.delete_collection(self.collection_name)
                        exists = False
                except Exception as e:
                    logger.debug(f"Could not inspect collection dim: {e}")

            if not exists:
                logger.info(f"Creating Qdrant collection: {self.collection_name} (dim: {settings.EMBEDDING_DIM})")
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=qmodels.VectorParams(
                        size=settings.EMBEDDING_DIM,
                        distance=qmodels.Distance.COSINE,
                    ),
                    optimizers_config=qmodels.OptimizersConfigDiff(
                        indexing_threshold=10000,
                    ),
                )
                if not settings.USE_LOCAL_QDRANT_STORAGE:
                    try:
                        self.client.create_payload_index(
                            collection_name=self.collection_name,
                            field_name="document_id",
                            field_schema=qmodels.PayloadSchemaType.KEYWORD,
                        )
                    except Exception:
                        pass
        except Exception as e:
            logger.error(f"Error checking/creating Qdrant collection: {str(e)}", exc_info=True)

    async def upsert_chunks(
        self,
        chunks: List[Dict[str, Any]],
    ) -> List[str]:
        if not chunks:
            return []

        texts_to_embed = [c.get("injected_content", c["content"]) for c in chunks]
        embeddings = self.embedding_fn.embed_documents(texts_to_embed)

        points = []
        vector_ids = []

        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            v_id = str(uuid.uuid4())
            vector_ids.append(v_id)

            payload = {
                "chunk_id": chunk.get("id", v_id),
                "document_id": chunk["document_id"],
                "document_name": chunk.get("document_name", "Unknown"),
                "chunk_index": chunk.get("chunk_index", idx),
                "page": chunk.get("metadata", {}).get("page", 1),
                "content": chunk["content"],
                "injected_content": chunk.get("injected_content", chunk["content"]),
                "tokens_count": chunk.get("tokens_count", 0),
                "metadata": chunk.get("metadata", {}),
            }

            if HAS_QDRANT and qmodels:
                point_obj = qmodels.PointStruct(id=v_id, vector=emb, payload=payload)
            else:
                class GenericPoint:
                    def __init__(self, id, vector, payload):
                        self.id = id
                        self.vector = vector
                        self.payload = payload
                point_obj = GenericPoint(id=v_id, vector=emb, payload=payload)

            points.append(point_obj)

        # Batch upsert
        batch_size = 64
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            self.client.upsert(
                collection_name=self.collection_name,
                points=batch,
            )

        logger.info(f"Upserted {len(points)} chunks into vector store collection '{self.collection_name}'.")
        return vector_ids

    async def search_dense(
        self,
        query: str,
        limit: int = settings.RETRIEVAL_TOP_K,
        document_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        query_vector = self.embedding_fn.embed_query(query)

        query_filter = None
        if document_ids and HAS_QDRANT and qmodels:
            query_filter = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="document_id",
                        match=qmodels.MatchAny(any=document_ids),
                    )
                ]
            )

        try:
            if hasattr(self.client, "query_points"):
                query_res = self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=limit,
                    with_payload=True,
                )
                results = getattr(query_res, "points", query_res)
            elif hasattr(self.client, "search"):
                results = self.client.search(
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    query_filter=query_filter,
                    limit=limit,
                    with_payload=True,
                )
            else:
                results = []

            formatted_results = []
            threshold = float(getattr(settings, "SIMILARITY_SCORE_THRESHOLD", 0.0) or 0.0)
            hits_list = list(results or [])
            for hit in hits_list:
                payload = getattr(hit, "payload", None) or {}
                score = float(getattr(hit, "score", 0.0) or 0.0)
                if threshold > 0 and score < threshold:
                    continue
                formatted_results.append({
                    "vector_id": getattr(hit, "id", None),
                    "score": score,
                    "chunk_id": payload.get("chunk_id", getattr(hit, "id", None)),
                    "document_id": payload.get("document_id"),
                    "document_name": payload.get("document_name"),
                    "chunk_index": payload.get("chunk_index"),
                    "page": payload.get("page"),
                    "content": payload.get("content"),
                    "metadata": payload.get("metadata", {}),
                })
            # Do not drop every hit because of a strict cosine cutoff
            if not formatted_results and hits_list:
                for hit in hits_list:
                    payload = getattr(hit, "payload", None) or {}
                    formatted_results.append({
                        "vector_id": getattr(hit, "id", None),
                        "score": float(getattr(hit, "score", 0.0) or 0.0),
                        "chunk_id": payload.get("chunk_id", getattr(hit, "id", None)),
                        "document_id": payload.get("document_id"),
                        "document_name": payload.get("document_name"),
                        "chunk_index": payload.get("chunk_index"),
                        "page": payload.get("page"),
                        "content": payload.get("content"),
                        "metadata": payload.get("metadata", {}),
                    })
            if not formatted_results and document_ids:
                return await self.search_dense(query, limit=limit, document_ids=None)
            return formatted_results
        except Exception as e:
            logger.error(f"Error executing dense vector search: {str(e)}", exc_info=True)
            return []

    async def get_all_document_chunks(
        self,
        document_ids: Optional[List[str]] = None,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        query_filter = None
        if document_ids and HAS_QDRANT and qmodels:
            query_filter = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="document_id",
                        match=qmodels.MatchAny(any=document_ids),
                    )
                ]
            )

        chunks_found = []
        try:
            points, _ = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
            for p in points:
                chunks_found.append({
                    "vector_id": p.id,
                    "chunk_id": p.payload.get("chunk_id", p.id),
                    "document_id": p.payload.get("document_id"),
                    "document_name": p.payload.get("document_name"),
                    "chunk_index": p.payload.get("chunk_index"),
                    "page": p.payload.get("page"),
                    "content": p.payload.get("content"),
                    "metadata": p.payload.get("metadata", {}),
                })
        except Exception as e:
            logger.debug(f"Vector store scroll fallback triggered: {str(e)}")

        if not chunks_found:
            try:
                from backend.app.core.database import AsyncSessionLocal
                from backend.app.models.entities import DocumentChunk, Document
                from sqlalchemy import select
                async with AsyncSessionLocal() as db:
                    stmt = select(DocumentChunk, Document.filename).join(Document, DocumentChunk.document_id == Document.id)
                    if document_ids:
                        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
                    res = await db.execute(stmt.limit(limit))
                    rows = res.all()
                    for chunk_row, doc_filename in rows:
                        meta = chunk_row.metadata_json or {}
                        chunks_found.append({
                            "vector_id": chunk_row.vector_id or chunk_row.id,
                            "chunk_id": chunk_row.id,
                            "document_id": chunk_row.document_id,
                            "document_name": doc_filename,
                            "chunk_index": chunk_row.chunk_index,
                            "page": meta.get("page", 1),
                            "content": chunk_row.content,
                            "metadata": meta,
                        })
            except Exception as e:
                logger.warning(f"Database chunk fallback failed: {str(e)}")

        return chunks_found

    async def delete_by_document_id(self, document_id: str) -> bool:
        try:
            if HAS_QDRANT and qmodels:
                self.client.delete(
                    collection_name=self.collection_name,
                    points_selector=qmodels.FilterSelector(
                        filter=qmodels.Filter(
                            must=[
                                qmodels.FieldCondition(
                                    key="document_id",
                                    match=qmodels.MatchValue(value=document_id),
                                )
                            ]
                        )
                    ),
                )
            else:
                self.client.delete(collection_name=self.collection_name)
            logger.info(f"Deleted vectors for document_id={document_id}.")
            return True
        except Exception as e:
            logger.error(f"Error deleting vectors for document {document_id}: {str(e)}", exc_info=True)
            return False


vector_store_service = QdrantVectorStoreService()
