"""EU AI Act PDF ingestion and tree building using PageIndex SDK."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import httpx

try:
    from pageindex import PageIndex
except ImportError:
    PageIndex = None  # type: ignore

from citelab.config import get_settings

logger = logging.getLogger(__name__)

# EU AI Act official PDF URL
EU_AI_ACT_PDF_URL = "https://www.europarl.europa.eu/doceo/document/TA-9-2024-0138_EN.pdf"
# Alternative: EUR-Lex PDF
EU_AI_ACT_PDF_ALT = "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:32024R1689"


class TreeBuilder:
    """Builds section/article tree from EU AI Act PDF using PageIndex."""

    def __init__(self, output_dir: Path | None = None):
        self.settings = get_settings()
        self.output_dir = output_dir or Path.cwd() / "artifacts"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def download_pdf(self, url: str = EU_AI_ACT_PDF_URL) -> Path:
        """Download EU AI Act PDF."""
        pdf_path = self.output_dir / "eu_ai_act.pdf"
        if pdf_path.exists():
            logger.info(f"PDF already exists at {pdf_path}")
            return pdf_path

        logger.info(f"Downloading PDF from {url}")
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            pdf_path.write_bytes(response.content)
            logger.info(f"Downloaded {len(response.content)} bytes to {pdf_path}")
        return pdf_path

    async def build_tree(self, pdf_path: Path | None = None) -> dict[str, Any]:
        """Build section/article tree using PageIndex SDK."""
        if pdf_path is None:
            pdf_path = await self.download_pdf()

        if PageIndex is None:
            logger.error("PageIndex SDK not installed. Install with: uv add pageindex")
            raise ImportError("PageIndex SDK not installed")

        logger.info("Building tree with PageIndex...")
        index = PageIndex()
        tree = await asyncio.to_thread(index.build, str(pdf_path))

        # Save raw tree
        tree_path = self.output_dir / "tree.json"
        tree_path.write_text(json.dumps(tree, indent=2, ensure_ascii=False))
        logger.info(f"Raw tree saved to {tree_path}")

        return tree

    def normalize_article_ids(self, tree: dict[str, Any]) -> dict[str, Any]:
        """Normalize article IDs to canonical format: Art. N(p), Annex X n(a)."""
        # This will be implemented based on PageIndex output structure
        # For now, return as-is
        return tree

    def extract_sections(self, tree: dict[str, Any]) -> dict[str, Any]:
        """Extract flat sections mapping from tree."""
        sections = {}

        def traverse(node: dict[str, Any], path: str = ""):
            node_id = node.get("id", "")
            title = node.get("title", "")
            content = node.get("content", "")
            page = node.get("page", 0)

            if node_id:
                current_path = f"{path}/{node_id}" if path else node_id
                if content.strip():
                    sections[current_path] = {
                        "id": node_id,
                        "title": title,
                        "content": content,
                        "page": page,
                        "path": current_path,
                    }

            for child in node.get("children", []):
                traverse(child, current_path if node_id else path)

        traverse(tree)
        return sections

    def save_sections(self, sections: dict[str, Any]) -> Path:
        """Save sections to JSON file."""
        sections_path = self.output_dir / "sections.json"
        sections_path.write_text(json.dumps(sections, indent=2, ensure_ascii=False))
        logger.info(f"Sections saved to {sections_path} ({len(sections)} sections)")
        return sections_path


async def build_tree(output_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Main entry point for tree building."""
    builder = TreeBuilder(output_dir)
    pdf_path = await builder.download_pdf()
    tree = await builder.build_tree(pdf_path)
    normalized_tree = builder.normalize_article_ids(tree)
    sections = builder.extract_sections(normalized_tree)
    builder.save_sections(sections)
    return normalized_tree, sections


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(build_tree())