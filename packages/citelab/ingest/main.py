"""Main ingestion pipeline for CiteLab."""

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

import typer
from qdrant_client import models
from qdrant_client.models import SparseVector

from citelab.embed import get_embedder
from citelab.ingest.chunker import chunk_articles
from citelab.ingest.tree_builder import EU_AI_ACT_PDF_URL, TreeBuilder, build_tree
from citelab.store.qdrant import get_qdrant_store
from citelab.store.r2 import get_r2_store

app = typer.Typer(name="citelab-ingest", help="CiteLab ingestion pipeline")
logger = logging.getLogger(__name__)

BATCH_SIZE = 100


def setup_logging(verbose: bool = False) -> None:
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        stream=sys.stdout,
    )


@app.command()
def download_pdf(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
    url: str = typer.Option(None, "--url", "-u"),
) -> None:
    """Download EU AI Act PDF."""
    setup_logging()
    builder = TreeBuilder(output_dir)
    pdf_url = url or EU_AI_ACT_PDF_URL
    pdf_path = asyncio.run(builder.download_pdf(pdf_url))
    logger.info(f"PDF saved to {pdf_path}")


@app.command(name="build-tree")
def build_tree_cmd(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
) -> None:
    """Build section/article tree from PDF."""
    setup_logging()
    tree, sections = asyncio.run(build_tree(output_dir))
    logger.info(f"Built tree with {len(sections)} sections")


@app.command()
def chunk(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
    chunk_size: int = typer.Option(512, "--size"),
    chunk_overlap: int = typer.Option(50, "--overlap"),
) -> None:
    """Chunk sections into article-aware pieces."""
    setup_logging()
    sections_path = output_dir / "sections.json"
    if not sections_path.exists():
        logger.error("sections.json not found. Run 'build-tree' first.")
        raise typer.Exit(1)

    sections = json.loads(sections_path.read_text())
    chunks = chunk_articles(sections, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    chunks_path = output_dir / "chunks.jsonl"
    with chunks_path.open("w") as f:
        for chunk in chunks:
            f.write(chunk.to_json() + "\n")

    logger.info(f"Created {len(chunks)} chunks, saved to {chunks_path}")


@app.command()
def embed_and_upsert(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
    batch_size: int = typer.Option(BATCH_SIZE, "--batch"),
) -> None:
    """Generate embeddings and upsert to Qdrant."""
    setup_logging()
    chunks_path = output_dir / "chunks.jsonl"
    if not chunks_path.exists():
        logger.error("chunks.jsonl not found. Run 'chunk' first.")
        raise typer.Exit(1)

    # Load chunks
    chunks: list[dict[str, Any]] = []
    with chunks_path.open() as f:
        for line in f:
            chunks.append(json.loads(line))

    logger.info(f"Loaded {len(chunks)} chunks")

    # Initialize embedder and Qdrant
    embedder = get_embedder()
    qdrant = get_qdrant_store()

    # Ensure collection exists
    qdrant.ensure_collection()

    # Process in batches
    texts = [c["text"] for c in chunks]
    dense_embeddings = embedder.embed_dense(texts)
    sparse_embeddings = embedder.embed_sparse(texts)

    points: list[models.PointStruct] = []
    for i, (chunk, dense_vec, sparse_vec) in enumerate(zip(chunks, dense_embeddings, sparse_embeddings, strict=False)):
        sparse_vector = SparseVector(indices=list(sparse_vec.keys()), values=list(sparse_vec.values()))
        point = models.PointStruct(
            id=i,
            vector={
                qdrant.settings.qdrant.dense_vector_name: dense_vec,
                qdrant.settings.qdrant.sparse_vector_name: sparse_vector,
            },
            payload=chunk,
        )
        points.append(point)

        if len(points) >= batch_size:
            qdrant.upsert_points(points)
            points = []

    if points:
        qdrant.upsert_points(points)

    logger.info(f"Upserted {len(chunks)} points to Qdrant")


@app.command()
def upload_artifacts(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
) -> None:
    """Upload artifacts to R2."""
    setup_logging()
    r2 = get_r2_store()

    artifacts = [
        ("tree.json", "tree.json"),
        ("sections.json", "sections.json"),
        ("chunks.jsonl", "chunks.jsonl"),
        ("eu_ai_act.pdf", "eu_ai_act.pdf"),
    ]

    for local_name, key in artifacts:
        local_path = output_dir / local_name
        if local_path.exists():
            r2.upload_file(local_path, key)
        else:
            logger.warning(f"Artifact not found: {local_path}")


@app.command()
def full(
    output_dir: Path = typer.Option(Path("artifacts"), "--output", "-o"),
    skip_download: bool = typer.Option(False, "--skip-download"),
    skip_embed: bool = typer.Option(False, "--skip-embed"),
    skip_upload: bool = typer.Option(False, "--skip-upload"),
) -> None:
    """Run full ingestion pipeline."""
    setup_logging(True)

    if not skip_download:
        logger.info("=== Step 1: Download PDF ===")
        builder = TreeBuilder(output_dir)
        asyncio.run(builder.download_pdf(EU_AI_ACT_PDF_URL))

    logger.info("=== Step 2: Build Tree ===")
    tree, sections = asyncio.run(build_tree(output_dir))

    logger.info("=== Step 3: Chunk Articles ===")
    chunks = chunk_articles(sections)

    chunks_path = output_dir / "chunks.jsonl"
    with chunks_path.open("w") as f:
        for chunk in chunks:
            f.write(chunk.to_json() + "\n")

    if not skip_embed:
        logger.info("=== Step 4: Embed and Upsert ===")
        embedder = get_embedder()
        qdrant = get_qdrant_store()
        qdrant.ensure_collection()

        # Convert chunks to dict for embedding
        chunk_dicts = [chunk.to_dict() for chunk in chunks]
        texts = [c["text"] for c in chunk_dicts]
        dense_embeddings = embedder.embed_dense(texts)
        sparse_embeddings = embedder.embed_sparse(texts)

        points = []
        for i, (chunk_dict, dense_vec, sparse_vec) in enumerate(zip(chunk_dicts, dense_embeddings, sparse_embeddings, strict=False)):
            sparse_vector = SparseVector(indices=list(sparse_vec.keys()), values=list(sparse_vec.values()))
            point = models.PointStruct(
                id=i,
                vector={
                    qdrant.settings.qdrant.dense_vector_name: dense_vec,
                    qdrant.settings.qdrant.sparse_vector_name: sparse_vector,
                },
                payload=chunk_dict,
            )
            points.append(point)

            if len(points) >= BATCH_SIZE:
                qdrant.upsert_points(points)
                points = []

        if points:
            qdrant.upsert_points(points)

        logger.info(f"Upserted {len(chunks)} points to Qdrant")

    if not skip_upload:
        logger.info("=== Step 5: Upload to R2 ===")
        r2 = get_r2_store()
        artifacts = [
            ("tree.json", "tree.json"),
            ("sections.json", "sections.json"),
            ("chunks.jsonl", "chunks.jsonl"),
            ("eu_ai_act.pdf", "eu_ai_act.pdf"),
        ]
        for local_name, key in artifacts:
            local_path = output_dir / local_name
            if local_path.exists():
                r2.upload_file(local_path, key)

    logger.info("=== Ingestion complete ===")


if __name__ == "__main__":
    app()