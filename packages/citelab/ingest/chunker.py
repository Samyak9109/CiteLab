"""Article-aware chunking for EU AI Act text."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from citelab.config import get_settings
from citelab.models import Passage

# Canonical article ID pattern: Art. 6(2), Annex III 4(a), etc.
ARTICLE_PATTERN = re.compile(
    r"(?:Article|Art\.)\s+(\d+)(?:\((\d+)\))?|Annex\s+([IVX]+)\s+(\d+)\(([a-z])\)",
    re.IGNORECASE,
)


@dataclass
class Chunk:
    """Represents a text chunk with article metadata."""

    text: str
    article_id: str
    paragraph: str
    page: int
    char_start: int
    char_end: int
    section_path: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "article_id": self.article_id,
            "paragraph": self.paragraph,
            "page": self.page,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "section_path": self.section_path,
        }

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def to_passage(self, score: float = 1.0, strategy: str = "ingest") -> Passage:
        """Convert to Passage model."""
        return Passage(
            text=self.text,
            article_id=self.article_id,
            paragraph=self.paragraph,
            page=self.page,
            char_start=self.char_start,
            char_end=self.char_end,
            score=score,
            strategy=strategy,
            section_path=self.section_path,
        )


class ArticleChunker:
    """Chunks text respecting article boundaries."""

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.settings = get_settings()

    def extract_article_id(self, text: str, default: str = "Unknown") -> tuple[str, str]:
        """Extract canonical article ID and paragraph from text."""
        match = ARTICLE_PATTERN.search(text)
        if not match:
            return default, ""

        if match.group(1):  # Article N(p)
            article_num = match.group(1)
            paragraph = match.group(2) or "1"
            return f"Art. {article_num}({paragraph})", paragraph
        else:  # Annex X n(a)
            annex = match.group(3)
            num = match.group(4)
            letter = match.group(5)
            return f"Annex {annex} {num}({letter})", f"{num}({letter})"

    def chunk_section(self, section: dict[str, Any]) -> list[Chunk]:
        """Chunk a single section, respecting article boundaries."""
        content = section.get("content", "")
        if not content.strip():
            return []

        section_path = section.get("path", "")
        page = section.get("page", 0)
        article_id, paragraph = self.extract_article_id(content, section_path)

        chunks = []
        char_offset = 0

        # Split by paragraphs first (double newlines)
        paragraphs = re.split(r"\n\s*\n", content)

        current_chunk = ""
        current_start = 0

        for para in paragraphs:
            para_stripped = para.strip()
            if not para_stripped:
                continue

            # Check if this paragraph starts a new article
            para_article_id, para_paragraph = self.extract_article_id(para_stripped, article_id)
            if para_article_id != article_id and current_chunk:
                # Article boundary crossed - finalize current chunk
                chunks.append(Chunk(
                    text=current_chunk.strip(),
                    article_id=article_id,
                    paragraph=paragraph,
                    page=page,
                    char_start=current_start,
                    char_end=char_offset,
                    section_path=section_path,
                ))
                current_chunk = ""
                current_start = char_offset
                article_id = para_article_id
                paragraph = para_paragraph

            # Add paragraph to current chunk
            if not current_chunk:
                current_start = char_offset

            current_chunk += para_stripped + "\n\n"
            char_offset += len(para_stripped) + 2

            # Check if chunk is too large
            if len(current_chunk) > self.chunk_size:
                # Split at sentence boundary if possible
                split_idx = self._find_split_point(current_chunk)
                if split_idx > self.min_chunk_size:
                    chunk_text = current_chunk[:split_idx].strip()
                    chunks.append(Chunk(
                        text=chunk_text,
                        article_id=article_id,
                        paragraph=paragraph,
                        page=page,
                        char_start=current_start,
                        char_end=current_start + split_idx,
                        section_path=section_path,
                    ))
                    # Keep overlap
                    current_chunk = current_chunk[max(0, split_idx - self.chunk_overlap):]
                    current_start = current_start + max(0, split_idx - self.chunk_overlap)
                # Otherwise keep accumulating (respect article boundary)

        # Don't forget the last chunk
        if current_chunk.strip() and len(current_chunk.strip()) >= self.min_chunk_size:
            chunks.append(Chunk(
                text=current_chunk.strip(),
                article_id=article_id,
                paragraph=paragraph,
                page=page,
                char_start=current_start,
                char_end=char_offset,
                section_path=section_path,
            ))

        return chunks

    def _find_split_point(self, text: str) -> int:
        """Find good split point near chunk_size (sentence boundary)."""
        # Try to split at sentence end near chunk_size
        target = self.chunk_size
        # Look for sentence endings near target
        for i in range(target, max(self.min_chunk_size, target - 100), -1):
            if i < len(text) and text[i] in ".!?" and (i + 1 >= len(text) or text[i + 1] in " \n"):
                return i + 1
        return target

    def chunk_all_sections(self, sections: dict[str, Any]) -> list[Chunk]:
        """Chunk all sections."""
        all_chunks = []
        for section in sections.values():
            all_chunks.extend(self.chunk_section(section))
        return all_chunks

    def save_chunks(self, chunks: list[Chunk], output_path: Path) -> None:
        """Save chunks to JSONL file."""
        with output_path.open("w") as f:
            for chunk in chunks:
                f.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")


def chunk_articles(
    sections: dict[str, Any],
    chunk_size: int = 512,
    chunk_overlap: int = 50,
) -> list[Chunk]:
    """Main entry point for article-aware chunking."""
    chunker = ArticleChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return chunker.chunk_all_sections(sections)


if __name__ == "__main__":
    # Test with sections.json
    sections_path = Path("artifacts/sections.json")
    if sections_path.exists():
        sections = json.loads(sections_path.read_text())
        chunks = chunk_articles(sections)
        # Created {len(chunks)} chunks
        pass
    else:
        # Run tree_builder.py first to generate sections.json
        pass