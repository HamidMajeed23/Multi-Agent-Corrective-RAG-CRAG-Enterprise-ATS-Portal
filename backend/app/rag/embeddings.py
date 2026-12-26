import math
from typing import List, Optional

from backend.app.core.config import settings
from backend.app.core.logging import logger

try:
    from langchain_core.embeddings import Embeddings
except ImportError:
    class Embeddings:
        def embed_documents(self, texts: List[str]) -> List[List[float]]:
            pass

        def embed_query(self, text: str) -> List[float]:
            pass


class FallbackDeterministicEmbeddings(Embeddings):
    """
    Deterministic local embeddings when sentence-transformers / API are unavailable.
    """

    def __init__(self, dim: int = None):
        self.dim = dim or settings.EMBEDDING_DIM

    def _embed_text(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        words = text.lower().split()
        for idx, word in enumerate(words):
            h = hash(word)
            pos = abs(h) % self.dim
            val = (h % 1000) / 1000.0
            vec[pos] += val * (1.0 / math.sqrt(idx + 1))

        for i in range(len(text) - 3):
            sub = text[i : i + 3]
            h = hash(sub)
            pos = abs(h) % self.dim
            vec[pos] += 0.1

        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_text(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed_text(text)


class SafeEmbeddingsProxy(Embeddings):
    def __init__(self, primary: Embeddings, fallback: Embeddings):
        self.primary = primary
        self.fallback = fallback

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        try:
            return self.primary.embed_documents(texts)
        except Exception as e:
            logger.warning(f"Primary embedding failed ({e}). Using deterministic fallback.")
            return self.fallback.embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        try:
            return self.primary.embed_query(text)
        except Exception as e:
            logger.warning(f"Primary query embedding failed ({e}). Using deterministic fallback.")
            return self.fallback.embed_query(text)


class SentenceTransformerEmbeddings(Embeddings):
    """Local HuggingFace embeddings via sentence-transformers (no API key)."""

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.dim = int(self.model.get_sentence_embedding_dimension())

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vectors]

    def embed_query(self, text: str) -> List[float]:
        vector = self.model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
        return vector.tolist()


class EmbeddingFactory:
    _instance: Optional[Embeddings] = None

    @classmethod
    def get_embeddings(cls) -> Embeddings:
        if cls._instance is not None:
            return cls._instance

        fallback = FallbackDeterministicEmbeddings(dim=settings.EMBEDDING_DIM)
        provider = (settings.EMBEDDING_PROVIDER or "huggingface").lower().strip()

        if provider in ("huggingface", "hf", "sentence-transformers", "local"):
            model_name = settings.HF_EMBEDDING_MODEL or settings.EMBEDDING_MODEL
            try:
                primary = SentenceTransformerEmbeddings(model_name)
                if primary.dim != settings.EMBEDDING_DIM:
                    logger.warning(
                        f"HF embedding dim {primary.dim} != configured EMBEDDING_DIM "
                        f"{settings.EMBEDDING_DIM}; using model dimension."
                    )
                cls._instance = SafeEmbeddingsProxy(primary, fallback)
                logger.info(f"Initialized HuggingFace embeddings: {model_name} (dim={primary.dim})")
                return cls._instance
            except Exception as e:
                logger.warning(f"Failed to load HF embeddings ({e}); using deterministic fallback.")

        if provider == "openai":
            api_key = settings.OPENAI_API_KEY
            try:
                api_key_value = api_key.get_secret_value()
            except Exception:
                api_key_value = api_key

            is_valid = bool(api_key_value) and isinstance(api_key_value, str) and len(api_key_value) > 10
            if is_valid:
                try:
                    from langchain_openai import OpenAIEmbeddings

                    primary = OpenAIEmbeddings(
                        model=settings.EMBEDDING_MODEL,
                        openai_api_key=api_key_value,
                        openai_api_base=settings.OPENAI_BASE_URL,
                    )
                    cls._instance = SafeEmbeddingsProxy(primary, fallback)
                    logger.info(f"Initialized OpenAI Embeddings: {settings.EMBEDDING_MODEL}")
                    return cls._instance
                except Exception as e:
                    logger.warning(f"Failed to initialize OpenAI Embeddings ({e}).")

        cls._instance = fallback
        logger.info(f"Initialized FallbackDeterministicEmbeddings (dim={settings.EMBEDDING_DIM})")
        return cls._instance
