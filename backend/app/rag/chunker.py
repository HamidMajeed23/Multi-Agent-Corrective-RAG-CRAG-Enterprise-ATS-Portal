import hashlib
from typing import Any, Dict, List, Optional
try:
    import tiktoken
except ImportError:
    tiktoken = None

from backend.app.core.config import settings
from backend.app.rag.cleaner import TextCleaner
from backend.app.rag.loader import DocumentPage


class ChunkItem:
    def __init__(
        self,
        content: str,
        chunk_index: int,
        tokens_count: int,
        metadata: Dict[str, Any],
        injected_content: str,
    ):
        self.content = content
        self.chunk_index = chunk_index
        self.tokens_count = tokens_count
        self.metadata = metadata
        self.injected_content = injected_content  # Content with contextual prefix for embeddings & retrieval


class RecursiveMetadataChunker:
    """
    Splits document pages recursively with configurable token overlap, performs MD5 content
    deduplication, and injects structural metadata into each chunk to maximize retrieval relevance.
    """

    def __init__(
        self,
        chunk_size: int = settings.CHUNK_SIZE,
        chunk_overlap: int = settings.CHUNK_OVERLAP,
        encoding_name: str = "cl100k_base",
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        if tiktoken:
            try:
                self.tokenizer = tiktoken.get_encoding(encoding_name)
            except Exception:
                self.tokenizer = None
        else:
            self.tokenizer = None

        self.separators = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "]

    def count_tokens(self, text: str) -> int:
        if self.tokenizer:
            return len(self.tokenizer.encode(text, disallowed_special=()))
        return max(1, len(text) // 4)

    def chunk_pages(
        self,
        pages: List[DocumentPage],
        document_id: str,
        document_name: str,
    ) -> List[ChunkItem]:
        all_chunks: List[ChunkItem] = []
        global_chunk_idx = 0
        seen_page_hashes = set()
        seen_chunk_hashes = set()

        for page in pages:
            raw_text = TextCleaner.clean(page.content)
            raw_text = TextCleaner.remove_boilerplate(raw_text)
            if not raw_text:
                continue

            # Smart Page-Level Deduplication via MD5 hash
            page_md5 = hashlib.md5(raw_text.strip().encode("utf-8")).hexdigest()
            if page_md5 in seen_page_hashes:
                continue
            seen_page_hashes.add(page_md5)

            page_chunks = self._split_text(raw_text)

            for chunk_text in page_chunks:
                clean_chunk = chunk_text.strip()
                if not clean_chunk:
                    continue

                # Smart Chunk-Level Deduplication via MD5 hash
                chunk_md5 = hashlib.md5(clean_chunk.encode("utf-8")).hexdigest()
                if chunk_md5 in seen_chunk_hashes:
                    continue
                seen_chunk_hashes.add(chunk_md5)

                tokens = self.count_tokens(clean_chunk)

                meta = {
                    "document_id": document_id,
                    "document_name": document_name,
                    "page": page.page_number,
                    "total_pages": page.metadata.get("total_pages", 1),
                    "file_type": page.metadata.get("file_type", "unknown"),
                    "chunk_index": global_chunk_idx,
                    "md5_hash": chunk_md5,
                }

                # Context Injection: prepend document & page summary header
                injected_prefix = f"[Document: {document_name} | Page: {page.page_number} | Chunk ID: {global_chunk_idx}]\n"
                injected_content = f"{injected_prefix}{clean_chunk}"

                chunk_obj = ChunkItem(
                    content=clean_chunk,
                    chunk_index=global_chunk_idx,
                    tokens_count=tokens,
                    metadata=meta,
                    injected_content=injected_content,
                )
                all_chunks.append(chunk_obj)
                global_chunk_idx += 1

        return all_chunks

    def _split_text(self, text: str) -> List[str]:
        tokens = self.count_tokens(text)
        if tokens <= self.chunk_size:
            return [text]

        return self._recursive_split(text, self.separators)

    def _recursive_split(self, text: str, separators: List[str]) -> List[str]:
        final_chunks: List[str] = []
        if not separators:
            # Base case: Character slice when no separator works
            chars_per_chunk = self.chunk_size * 4
            chars_overlap = self.chunk_overlap * 4
            start = 0
            while start < len(text):
                end = start + chars_per_chunk
                final_chunks.append(text[start:end])
                start += (chars_per_chunk - chars_overlap)
            return final_chunks

        sep = separators[0]
        splits = text.split(sep)
        good_splits: List[str] = []

        for s in splits:
            if not s.strip():
                continue
            if self.count_tokens(s) < self.chunk_size:
                good_splits.append(s)
            else:
                if good_splits:
                    merged = self._merge_splits(good_splits, sep)
                    final_chunks.extend(merged)
                    good_splits = []
                sub_chunks = self._recursive_split(s, separators[1:])
                final_chunks.extend(sub_chunks)

        if good_splits:
            merged = self._merge_splits(good_splits, sep)
            final_chunks.extend(merged)

        return final_chunks

    def _merge_splits(self, splits: List[str], separator: str) -> List[str]:
        merged: List[str] = []
        current_chunk: List[str] = []
        current_tokens = 0

        for split in splits:
            split_tokens = self.count_tokens(split)
            if current_tokens + split_tokens > self.chunk_size and current_chunk:
                merged.append(separator.join(current_chunk))
                # Retain overlap from end of current chunk
                overlap_chunk: List[str] = []
                overlap_tokens = 0
                for item in reversed(current_chunk):
                    item_tok = self.count_tokens(item)
                    if overlap_tokens + item_tok <= self.chunk_overlap:
                        overlap_chunk.insert(0, item)
                        overlap_tokens += item_tok
                    else:
                        break
                current_chunk = overlap_chunk
                current_tokens = overlap_tokens

            current_chunk.append(split)
            current_tokens += split_tokens

        if current_chunk:
            merged.append(separator.join(current_chunk))

        return merged
