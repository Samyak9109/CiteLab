"""Agentic (LangGraph) retrieval strategy for CiteLab."""

import logging

from langgraph.graph import END, StateGraph

from citelab.embed import get_embedder
from citelab.llm import get_llm
from citelab.models import Passage
from citelab.store.qdrant import get_qdrant_store
from citelab.strategies.base import BaseRetriever

logger = logging.getLogger(__name__)


class AgentState(dict):
    """State for the agentic retrieval graph."""
    question: str
    k: int
    rewritten_question: str | None
    retrieved: list[Passage]
    attempt: int
    max_attempts: int


class AgenticRetriever(BaseRetriever):
    """Agentic retrieval using LangGraph (rewrite → retrieve → grade → retry)."""

    def __init__(
        self,
        k: int = 5,
        score_threshold: float | None = None,
        max_attempts: int = 3,
    ):
        super().__init__(k=k, score_threshold=score_threshold)
        self.max_attempts = max_attempts
        self.embedder = get_embedder()
        self.qdrant = get_qdrant_store()
        self.llm = get_llm()
        self._graph = self._build_graph()

    @property
    def name(self) -> str:
        return "agentic"

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph retrieval loop."""
        workflow = StateGraph(AgentState)

        workflow.add_node("rewrite", self._rewrite_question)
        workflow.add_node("retrieve", self._retrieve)
        workflow.add_node("grade", self._grade_results)

        workflow.set_entry_point("rewrite")
        workflow.add_edge("rewrite", "retrieve")
        workflow.add_edge("retrieve", "grade")

        workflow.add_conditional_edges(
            "grade",
            self._should_retry,
            {
                "retry": "rewrite",
                "done": END,
            },
        )

        return workflow.compile()

    def _rewrite_question(self, state: AgentState) -> AgentState:
        """Rewrite the question for better retrieval."""
        if state["attempt"] == 0:
            return {**state, "rewritten_question": state["question"]}

        prompt = f"""The previous search for this question didn't return relevant results.
Original question: {state["question"]}
Previous rewritten question: {state["rewritten_question"]}

Rewrite the question to be more specific and searchable. Focus on key legal terms, article numbers, or specific concepts from the EU AI Act.

Return ONLY the rewritten question."""

        rewritten = self.llm.complete(prompt, temperature=0.3)
        return {**state, "rewritten_question": rewritten.strip(), "attempt": state["attempt"] + 1}

    def _retrieve(self, state: AgentState) -> AgentState:
        """Retrieve passages using hybrid search."""
        question = state["rewritten_question"] or state["question"]
        dense_vector = self.embedder.embed_query_dense(question)
        sparse_vector = self.embedder.embed_query_sparse(question)

        results = self.qdrant.search_hybrid(
            dense_vector=dense_vector,
            sparse_vector=sparse_vector,
            limit=state["k"] * 2,
        )

        passages = []
        for result in results:
            payload = result.payload or {}
            passage = Passage(
                text=payload.get("text", ""),
                article_id=payload.get("article_id", "Unknown"),
                paragraph=payload.get("paragraph", ""),
                page=payload.get("page", 0),
                char_start=payload.get("char_start", 0),
                char_end=payload.get("char_end", 0),
                score=result.score,
                strategy=self.name,
                section_path=payload.get("section_path"),
            )
            passages.append(passage)

        return {**state, "retrieved": passages}

    def _grade_results(self, state: AgentState) -> AgentState:
        """Grade retrieved passages for relevance."""
        if not state["retrieved"]:
            return {**state, "grade": "fail"}

        question = state["question"]
        passages_text = "\n\n".join([
            f"[{i+1}] {p.article_id}: {p.text[:300]}"
            for i, p in enumerate(state["retrieved"][:5])
        ])

        prompt = f"""Grade the relevance of these retrieved passages for the question.

Question: {question}

Passages:
{passages_text}

Are these passages relevant and sufficient to answer the question? Answer YES or NO with brief reasoning."""

        response = self.llm.complete(prompt, temperature=0.1)
        grade = "pass" if response.strip().upper().startswith("YES") else "fail"

        return {**state, "grade": grade}

    def _should_retry(self, state: AgentState) -> str:
        """Decide whether to retry retrieval."""
        if state["grade"] == "pass" or state["attempt"] >= state["max_attempts"]:
            return "done"
        return "retry"

    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Run the agentic retrieval graph."""
        initial_state = AgentState(
            question=question,
            k=k,
            rewritten_question=None,
            retrieved=[],
            attempt=0,
            max_attempts=self.max_attempts,
        )

        final_state = self._graph.invoke(initial_state)
        return final_state.get("retrieved", [])[:k]