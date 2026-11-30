"""Vectorless (PageIndex tree walk) retrieval strategy for CiteLab."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from citelab.embed import get_embedder
from citelab.llm import get_llm
from citelab.models import Passage
from citelab.store.r2 import get_r2_store
from citelab.strategies.base import BaseRetriever

logger = logging.getLogger(__name__)


@dataclass
class _NodeContext:
    """Context for processing a node during tree walk."""
    sections: dict[str, Any]
    visited_paths: set[str]
    collected_sections: list[dict[str, Any]]
    next_nodes: list[dict[str, Any]]
    question: str


class VectorlessRetriever(BaseRetriever):
    """Vectorless retrieval via PageIndex tree walk using LLM navigation."""

    def __init__(
        self,
        k: int = 5,
        score_threshold: float | None = None,
        max_hops: int = 3,
    ):
        super().__init__(k=k, score_threshold=score_threshold)
        self.max_hops = max_hops
        self.llm = get_llm()
        self.embedder = get_embedder()
        self.r2 = get_r2_store()
        self._tree: dict[str, Any] | None = None
        self._sections: dict[str, Any] | None = None

    @property
    def name(self) -> str:
        return "vectorless"

    def _load_tree(self) -> dict[str, Any]:
        """Load tree from R2 or local artifact."""
        if self._tree is not None:
            return self._tree

        # Try local first
        local_path = Path("artifacts/tree.json")
        if local_path.exists():
            self._tree = json.loads(local_path.read_text())
            return self._tree

        # Try R2
        if self.r2.client:
            try:
                self._tree = self.r2.download_json("tree.json")
                return self._tree
            except Exception as e:
                logger.warning(f"Failed to load tree from R2: {e}")

        raise RuntimeError("Tree not found. Run ingestion first.")

    def _load_sections(self) -> dict[str, Any]:
        """Load sections from R2 or local artifact."""
        if self._sections is not None:
            return self._sections

        local_path = Path("artifacts/sections.json")
        if local_path.exists():
            self._sections = json.loads(local_path.read_text())
            return self._sections

        if self.r2.client:
            try:
                self._sections = self.r2.download_json("sections.json")
                return self._sections
            except Exception as e:
                logger.warning(f"Failed to load sections from R2: {e}")

        raise RuntimeError("Sections not found. Run ingestion first.")

    def _navigate_tree(
        self,
        question: str,
        node: dict[str, Any],
        path: str = "",
    ) -> list[str]:
        """Use LLM to select relevant child nodes."""
        self._load_tree()

        # Build prompt with available children
        children = node.get("children", [])
        if not children:
            return []

        children_summary = "\n".join([
            f"- {c.get('id', '')}: {c.get('title', '')[:100]}"
            for c in children
        ])

        prompt = f"""You are navigating the EU AI Act table of contents to find relevant sections for a question.

Question: {question}

Current path: {path or 'root'}
Available children:
{children_summary}

Select the most relevant child IDs (comma-separated) that might contain the answer. Return ONLY the IDs, e.g., "Art. 6, Annex III"."""

        response = self.llm.complete(prompt, temperature=0.0)

        # Parse selected IDs
        selected = [s.strip() for s in response.split(",") if s.strip()]
        return selected

    def _collect_leaf_sections(self, node: dict[str, Any], sections: dict[str, Any], collected: list[dict[str, Any]]) -> None:
        """Recursively collect leaf sections from a node."""
        if not node.get("children"):
            section_path = node.get("path", node.get("id", ""))
            if section_path in sections:
                section = sections[section_path]
                if section.get("content", "").strip():
                    collected.append(section)
        else:
            for child in node.get("children", []):
                self._collect_leaf_sections(child, sections, collected)

    def _process_node(
        self,
        node: dict[str, Any],
        ctx: _NodeContext,
    ) -> None:
        """Process a single node during tree walk."""
        path = node.get("id", "") or "root"
        if path in ctx.visited_paths:
            return
        ctx.visited_paths.add(path)

        # If leaf node, collect section content
        if not node.get("children"):
            section_path = node.get("path", path)
            if section_path in ctx.sections:
                section = ctx.sections[section_path]
                if section.get("content", "").strip():
                    ctx.collected_sections.append(section)
        else:
            # Navigate to children
            selected = self._navigate_tree(ctx.question, node, path)
            for child_id in selected:
                for child in node.get("children", []):
                    if child.get("id") == child_id:
                        ctx.next_nodes.append(child)
                        break

    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Retrieve using tree walk navigation."""
        sections = self._load_sections()

        # Start from root
        current_nodes = [self._load_tree()]
        visited_paths = set()
        collected_sections = []

        for _ in range(self.max_hops):
            next_nodes = []

            ctx = _NodeContext(
                sections=sections,
                visited_paths=visited_paths,
                collected_sections=collected_sections,
                next_nodes=next_nodes,
                question=question,
            )

            for node in current_nodes:
                self._process_node(node, ctx)

            if not next_nodes:
                break

            current_nodes = next_nodes

        # If we didn't collect enough, add all leaf sections from final nodes
        if len(collected_sections) < k:
            for node in current_nodes:
                self._collect_leaf_sections(node, sections, collected_sections)

        # Convert to passages
        passages = []
        for idx, section in enumerate(collected_sections[:k]):
            passage = Passage(
                text=section.get("content", ""),
                article_id=section.get("id", "Unknown"),
                paragraph=section.get("id", ""),
                page=section.get("page", 0),
                char_start=0,
                char_end=len(section.get("content", "")),
                score=1.0 / (idx + 1),
                strategy=self.name,
                section_path=section.get("path"),
            )
            passages.append(passage)

        logger.debug(f"Vectorless retrieved {len(passages)} passages for query")
        return passages