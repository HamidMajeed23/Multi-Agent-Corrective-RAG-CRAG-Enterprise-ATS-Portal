import re
import unicodedata


class TextCleaner:
    """
    Cleans, normalizes, and repairs raw extracted text from PDF/DOCX/TXT files.
    """

    @staticmethod
    def clean(text: str) -> str:
        if not text:
            return ""

        # 1. Unicode NFKC Normalization
        text = unicodedata.normalize("NFKC", text)

        # 2. Fix broken hyphenated line breaks (e.g., "re- \n trieval" -> "retrieval")
        text = re.sub(r"(\b\w+)-\s*\n\s*(\w+\b)", r"\1\2", text)

        # 3. Replace non-standard whitespace characters (non-breaking spaces, zero-width spaces, etc.)
        text = re.sub(r"[\u00A0\u1680\u2000-\u200B\u202F\u205F\u3000\uFEFF]", " ", text)

        # 4. Remove unprintable/null control characters except standard tab and newlines
        text = "".join(ch for ch in text if ch in ["\n", "\r", "\t"] or unicodedata.category(ch)[0] != "C")

        # 5. Fix repetitive newlines (more than 2 consecutive newlines collapsed to 2)
        text = re.sub(r"\n{3,}", "\n\n", text)

        # 6. Fix spaces within lines (collapse multiple spaces into single space)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
        cleaned_text = "\n".join(lines).strip()

        return cleaned_text

    @staticmethod
    def remove_boilerplate(text: str) -> str:
        """
        Removes common page numbering patterns like 'Page 1 of 10' or '--- Page 2 ---'
        """
        text = re.sub(r"(?i)\bpage\s+\d+\s+(of\s+\d+)?\b", "", text)
        text = re.sub(r"[-=]{3,}\s*\d+\s*[-=]{3,}", "", text)
        return text.strip()
