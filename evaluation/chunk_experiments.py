"""Chunking experiments to compare recall across chunk configurations.

Runs three configurations: (300,50), (600,120), (1000,200).
For each uploaded document a representative query is derived from the first chunk
and we measure Recall@K (K in 1,4,8,12) defined as whether the originating
document appears among the top-K returned chunks.

This script uses the project's loader, chunker and vector store services and
is async-safe. It writes a JSON summary and a small Markdown justification.
"""
import asyncio
import json
import os
import time
from typing import Dict, List

from backend.app.rag.loader import MultiFormatDocumentLoader
from backend.app.rag.chunker import RecursiveMetadataChunker
from backend.app.rag.vector_store import QdrantVectorStoreService, vector_store_service
from backend.app.core.logging import logger


UPLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploaded_documents"))
OUTPUT_JSON = os.path.join(os.path.dirname(__file__), "chunk_experiments_results.json")
OUTPUT_MD = os.path.join(os.path.dirname(__file__), "evaluation_results.md")


CONFIGS = [
    (300, 50),
    (600, 120),
    (1000, 200),
]


async def run_one_config(chunk_size: int, chunk_overlap: int) -> Dict:
    start = time.time()
    logger.info(f"Running chunk experiment: size={chunk_size}, overlap={chunk_overlap}")

    chunker = RecursiveMetadataChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    # gather document files
    if not os.path.isdir(UPLOAD_DIR):
        raise RuntimeError(f"Upload directory not found: {UPLOAD_DIR}")

    files = [f for f in os.listdir(UPLOAD_DIR) if os.path.isfile(os.path.join(UPLOAD_DIR, f))]
    if not files:
        raise RuntimeError(f"No uploaded documents found in {UPLOAD_DIR}")

    summary = {
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "documents": {},
        "metrics": {},
    }

    # Clear vector store (best-effort) to isolate experiments
    try:
        await vector_store_service.delete_by_document_id("__ALL__")
    except Exception:
        # Some vector stores may not support a global delete selector; ignore
        pass

    # Index all documents' chunks
    doc_queries = []  # (filename, representative_query)

    for filename in files:
        path = os.path.join(UPLOAD_DIR, filename)
        try:
            pages = MultiFormatDocumentLoader.load(path, original_filename=filename)
        except Exception as e:
            logger.warning(f"Failed to load {filename}: {str(e)}")
            continue

        chunks = chunker.chunk_pages(pages, document_id=filename, document_name=filename)
        # convert to dicts for vector store
        chunk_dicts = []
        for c in chunks:
            chunk_dicts.append({
                "content": c.content,
                "injected_content": c.injected_content,
                "document_id": filename,
                "document_name": filename,
                "chunk_index": c.chunk_index,
                "tokens_count": c.tokens_count,
                "metadata": c.metadata,
            })

        # upsert into vector store
        try:
            await vector_store_service.upsert_chunks(chunk_dicts)
        except Exception as e:
            logger.warning(f"Upsert failed for {filename}: {str(e)}")

        # Representative query: first 150 characters of first chunk (if available)
        rep_q = None
        if chunks:
            rep_q = chunks[0].content.strip()[:150]
            # ensure query is not empty
            if not rep_q:
                rep_q = "".join(chunks[0].content.split())[:150]

        doc_queries.append((filename, rep_q))

        summary["documents"][filename] = {"num_chunks": len(chunks)}

    # For each document-derived query, compute Recall@K
    topk_list = [1, 4, 8, 12]
    recalls = {k: 0 for k in topk_list}
    total = 0

    for filename, q in doc_queries:
        if not q:
            continue
        total += 1
        try:
            hits = await vector_store_service.search_dense(q, limit=12)
        except Exception as e:
            logger.warning(f"Search failed for query from {filename}: {str(e)}")
            hits = []

        hit_docs = [h.get("document_name") for h in hits if h.get("document_name")]

        for k in topk_list:
            top_k_docs = hit_docs[:k]
            if filename in top_k_docs:
                recalls[k] += 1

    if total == 0:
        raise RuntimeError("No valid representative queries found for recall evaluation.")

    recall_rates = {f"recall@{k}": round(recalls[k] / total, 3) for k in topk_list}

    summary["metrics"] = {
        "total_documents_evaluated": total,
        **recall_rates,
        "duration_seconds": round(time.time() - start, 2),
    }

    return summary


async def main():
    results = []
    for size, overlap in CONFIGS:
        try:
            res = await run_one_config(size, overlap)
            results.append(res)
        except Exception as e:
            logger.error(f"Experiment failed for ({size},{overlap}): {str(e)}")

    # Persist JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    # Produce a short Markdown justification and pick default
    # Choose config with highest recall@4 (balanced between precision and context)
    best = None
    best_score = -1
    for r in results:
        score = r.get("metrics", {}).get("recall@4", 0)
        if score > best_score:
            best_score = score
            best = r

    md_lines = [
        "# Chunking Experiments Results",
        "",
        f"Generated on: {time.ctime()}",
        "",
        "## Configurations Tested",
    ]
    for r in results:
        md_lines.append(f"- chunk_size={r['chunk_size']}, overlap={r['chunk_overlap']}: {r['metrics']}")

    md_lines.extend([
        "",
        "## Selected Default",
    ])

    if best:
        md_lines.append(f"The chosen default configuration is chunk_size={best['chunk_size']}, chunk_overlap={best['chunk_overlap']} because it achieved the highest Recall@4 = {best['metrics'].get('recall@4')}")
    else:
        md_lines.append("No configuration produced usable results; inspect logs and vector store connectivity.")

    md_lines.append("")
    md_lines.append("## Full JSON Results")
    md_lines.append("\n``json\n" + json.dumps(results, indent=2) + "\n``")

    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    print(f"Wrote experiment JSON to: {OUTPUT_JSON}")
    print(f"Wrote markdown justification to: {OUTPUT_MD}")


if __name__ == "__main__":
    asyncio.run(main())
