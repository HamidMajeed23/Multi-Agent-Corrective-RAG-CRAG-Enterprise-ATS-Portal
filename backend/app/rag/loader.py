import csv
import io
import os
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.logging import logger
from backend.app.rag.content_quality import is_unusable_chunk


class DocumentPage:
    def __init__(self, content: str, page_number: int, metadata: Optional[Dict[str, Any]] = None):
        self.content = content
        self.page_number = page_number
        self.metadata = metadata or {}


class MultiFormatDocumentLoader:
    """
    Robust multi-format document loader supporting PDF, DOCX, TXT, MD, CSV, etc.
    Extracts text page-by-page or section-by-section with rich metadata.
    """

    @staticmethod
    def load(file_path: str, original_filename: Optional[str] = None) -> List[DocumentPage]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        filename = original_filename or os.path.basename(file_path)
        ext = os.path.splitext(filename)[1].lower()

        logger.info(f"Loading document: {filename} (format: {ext})")

        try:
            if ext == ".pdf":
                return MultiFormatDocumentLoader._load_pdf(file_path, filename)
            elif ext in [".docx", ".doc"]:
                return MultiFormatDocumentLoader._load_docx(file_path, filename)
            elif ext in [".txt", ".md", ".json", ".log"]:
                return MultiFormatDocumentLoader._load_text(file_path, filename)
            elif ext == ".csv":
                return MultiFormatDocumentLoader._load_csv(file_path, filename)
            else:
                # Default fallback text loader
                return MultiFormatDocumentLoader._load_text(file_path, filename)
        except Exception as e:
            logger.error(f"Error loading document '{filename}': {str(e)}", exc_info=True)
            raise RuntimeError(f"Failed to parse document '{filename}': {str(e)}")

    @staticmethod
    def _page_metadata(filename: str, page_number: int, total_pages: int, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        meta = {
            "source": filename,
            "total_pages": total_pages,
            "page": page_number,
            "file_type": "pdf",
        }
        if extra:
            meta.update(extra)
        return meta

    @staticmethod
    def _pdfminer_text(file_path: str) -> str:
        try:
            from pdfminer.high_level import extract_text
        except ImportError:
            return ""
        try:
            return extract_text(file_path) or ""
        except Exception as e:
            logger.warning(f"pdfminer extraction failed for '{file_path}': {e}")
            return ""

    @staticmethod
    def _collect_page_images(page) -> List[Tuple[bytes, str]]:
        images: List[Tuple[bytes, str]] = []
        try:
            for img in getattr(page, "images", []) or []:
                data = getattr(img, "data", None)
                name = getattr(img, "name", "image") or "image"
                if data:
                    images.append((data, str(name)))
        except Exception as e:
            logger.debug(f"Could not collect PDF page images: {e}")
        return images

    @staticmethod
    def _ocr_images(images: List[Tuple[bytes, str]], filename: str, page_number: int) -> str:
        """OCR scanned page images with Gemini vision when a Google API key is configured."""
        if not images:
            return ""
        try:
            from backend.app.core.config import settings
            from backend.app.services.llm import _secret_value
        except Exception:
            return ""

        api_key = _secret_value(getattr(settings, "GOOGLE_API_KEY", None))
        if not api_key or len(api_key) < 10:
            logger.warning(
                "Scanned PDF page has no text layer; set GOOGLE_API_KEY to OCR '%s' p.%s",
                filename,
                page_number,
            )
            return ""

        try:
            from PIL import Image
            import io
        except ImportError:
            logger.warning("Pillow not installed; cannot OCR scanned PDFs.")
            return ""

        pil_images = []
        for data, _name in images:
            try:
                img = Image.open(io.BytesIO(data))
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                max_side = 1024
                width, height = img.size
                if max(width, height) > max_side:
                    scale = max_side / float(max(width, height))
                    img = img.resize((int(width * scale), int(height * scale)))
                pil_images.append(img)
            except Exception as e:
                logger.debug(f"Skipping unreadable PDF image on p.{page_number}: {e}")

        if not pil_images:
            return ""

        try:
            # Modern Google GenAI SDK (matching our installed environment)
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                "Extract and transcribe all text visible in this scanned document page accurately. "
                "Preserve headings, numbers, tables, and bullet points where applicable. "
                "Return plain extracted text only. If the page contains no text, return an empty string."
            )
            # Use only the first primary image to prevent payload bloat
            response = client.models.generate_content(
                model="gemini-3.6-flash",
                contents=[prompt, pil_images[0]]
            )
            text = (getattr(response, "text", None) or "").strip()
            if text:
                logger.info(f"OCR successfully extracted {len(text)} chars from '{filename}' page {page_number}")
            return text
        except Exception as e:
            logger.warning(f"Gemini OCR skipped/failed for '{filename}' page {page_number}: {e}")
            return ""

    @staticmethod
    def _load_pdf(file_path: str, filename: str) -> List[DocumentPage]:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise RuntimeError("pypdf is required to parse PDF files. Install via 'pip install pypdf'.")

        pages: List[DocumentPage] = []
        with open(file_path, "rb") as f:
            reader = PdfReader(f)
            total_pages = len(reader.pages)
            for idx, page in enumerate(reader.pages):
                text = (page.extract_text() or "").strip()
                ocr_used = False
                if len(text) < 30:
                    images = MultiFormatDocumentLoader._collect_page_images(page)
                    if images:
                        ocr_text = MultiFormatDocumentLoader._ocr_images(images, filename, idx + 1)
                        if ocr_text.strip():
                            text = ocr_text.strip()
                            ocr_used = True
                if text.strip() and not is_unusable_chunk(text):
                    pages.append(
                        DocumentPage(
                            content=text,
                            page_number=idx + 1,
                            metadata=MultiFormatDocumentLoader._page_metadata(
                                filename,
                                idx + 1,
                                total_pages,
                                {"ocr": ocr_used} if ocr_used else None,
                            ),
                        )
                    )

        if not pages:
            miner_text = MultiFormatDocumentLoader._pdfminer_text(file_path).strip()
            if miner_text and not is_unusable_chunk(miner_text) and len(miner_text) > 20:
                pages.append(
                    DocumentPage(
                        content=miner_text,
                        page_number=1,
                        metadata=MultiFormatDocumentLoader._page_metadata(filename, 1, 1),
                    )
                )

        if not pages:
            raise RuntimeError(
                f"'{filename}' is a scanned or empty PDF with no extractable text. "
                "Set GOOGLE_API_KEY so scanned pages can be OCR'd, then re-upload the file, "
                "or upload a text-based PDF/DOCX/TXT instead."
            )
        return pages

    @staticmethod
    def _load_docx(file_path: str, filename: str) -> List[DocumentPage]:
        try:
            from docx import Document as DocxDocument
        except ImportError:
            raise RuntimeError("python-docx is required to parse DOCX files. Install via 'pip install python-docx'.")

        doc = DocxDocument(file_path)
        full_text: List[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                full_text.append(para.text)

        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    full_text.append(row_text)

        content = "\n\n".join(full_text)
        return [
            DocumentPage(
                content=content,
                page_number=1,
                metadata={
                    "source": filename,
                    "total_pages": 1,
                    "page": 1,
                    "file_type": "docx",
                },
            )
        ]

    @staticmethod
    def _load_text(file_path: str, filename: str) -> List[DocumentPage]:
        encodings = ["utf-8", "utf-8-sig", "utf-16", "latin-1", "cp1252"]
        content = ""
        for enc in encodings:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue

        return [
            DocumentPage(
                content=content,
                page_number=1,
                metadata={
                    "source": filename,
                    "total_pages": 1,
                    "page": 1,
                    "file_type": "txt",
                },
            )
        ]

    @staticmethod
    def _load_csv(file_path: str, filename: str) -> List[DocumentPage]:
        rows: List[str] = []
        with open(file_path, mode="r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            headers = next(reader, None)
            if headers:
                header_str = " | ".join(headers)
                rows.append(f"Headers: {header_str}")
            for row_idx, row in enumerate(reader):
                if any(cell.strip() for cell in row):
                    rows.append(f"Row {row_idx + 1}: " + " | ".join(row))

        content = "\n".join(rows)
        return [
            DocumentPage(
                content=content,
                page_number=1,
                metadata={
                    "source": filename,
                    "total_pages": 1,
                    "page": 1,
                    "file_type": "csv",
                },
            )
        ]
