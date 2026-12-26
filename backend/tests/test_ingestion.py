import os
import sys
import tempfile

# Add project root to sys.path so tests can be run from anywhere without PYTHONPATH issues
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.app.rag.cleaner import TextCleaner
from backend.app.rag.chunker import RecursiveMetadataChunker
from backend.app.rag.loader import MultiFormatDocumentLoader, DocumentPage


def test_text_cleaner():
    raw_text = "This is a test- \n case with   multiple    spaces and \n\n\n excessive newlines."
    cleaned = TextCleaner.clean(raw_text)
    assert "testcase" in cleaned
    assert "multiple spaces" in cleaned
    assert "\n\n\n" not in cleaned
    print("[OK] test_text_cleaner passed")


def test_recursive_chunker():
    chunker = RecursiveMetadataChunker(chunk_size=50, chunk_overlap=10)
    pages = [
        DocumentPage(
            content="Corrective RAG (CRAG) is an advanced multi-agent architecture designed to self-correct retrieval inaccuracies. It employs an automated document grader to filter irrelevant contexts and a query reformulation module to dynamically expand search parameters when initial retrieval is inadequate.",
            page_number=1,
            metadata={"source": "crag_paper.pdf", "total_pages": 1},
        )
    ]

    chunks = chunker.chunk_pages(pages, document_id="doc-123", document_name="crag_paper.pdf")
    assert len(chunks) >= 1
    assert chunks[0].metadata["document_id"] == "doc-123"
    assert chunks[0].metadata["page"] == 1
    assert "Corrective RAG" in chunks[0].content
    assert "[Document: crag_paper.pdf" in chunks[0].injected_content
    print("[OK] test_recursive_chunker passed")


def test_txt_loader():
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("Line 1: Enterprise RAG Architecture\nLine 2: LangGraph execution engine.")
        temp_path = f.name

    try:
        pages = MultiFormatDocumentLoader.load(temp_path, original_filename="test.txt")
        assert len(pages) == 1
        assert "Enterprise RAG Architecture" in pages[0].content
        assert pages[0].metadata["file_type"] == "txt"
        print("[OK] test_txt_loader passed")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def test_csv_loader():
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write("Service,Latency,Status\nQdrant,5ms,Healthy\nPostgres,2ms,Healthy")
        temp_path = f.name

    try:
        pages = MultiFormatDocumentLoader.load(temp_path, original_filename="status.csv")
        assert len(pages) == 1
        assert "Headers: Service | Latency | Status" in pages[0].content
        assert "Qdrant | 5ms | Healthy" in pages[0].content
        print("[OK] test_csv_loader passed")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


if __name__ == "__main__":
    print("Running ingestion tests...")
    test_text_cleaner()
    test_recursive_chunker()
    test_txt_loader()
    test_csv_loader()
    print("\nAll ingestion tests passed successfully!")
