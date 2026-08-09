"""
Retrieval core: chunking, in-memory vector index, similarity search.

Kept free of Flask so it can be unit-tested (and reused by evals) directly.
"""

import glob
import os
import re
from dataclasses import dataclass

import numpy as np

import llm


@dataclass
class Chunk:
    source: str  # e.g. "refunds.md" — becomes the citation
    text: str


@dataclass
class Index:
    chunks: list
    vectors: np.ndarray  # (n_chunks, dim), L2-normalized


def load_documents(data_dir):
    """Load every markdown article in data_dir as (source_name, text)."""
    docs = []
    for path in sorted(glob.glob(os.path.join(data_dir, "*.md"))):
        with open(path, "r", encoding="utf-8") as f:
            docs.append((os.path.basename(path), f.read().strip()))
    return docs


def chunk_documents(docs):
    """Split each article into paragraph chunks, prefixed with its title.

    The articles are short (title + a paragraph or two), so paragraphs are the
    natural retrieval unit. Each chunk carries the article title for context and
    the source filename for citation.
    """
    chunks = []
    for source, text in docs:
        lines = text.splitlines()
        title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else ""
        body = "\n".join(lines[1:]) if title else text
        for para in re.split(r"\n\s*\n", body):
            para = " ".join(para.split())
            if para:
                chunks.append(Chunk(source=source, text=f"{title}: {para}" if title else para))
    return chunks


def _normalize(matrix):
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.maximum(norms, 1e-12)


def build_index(chunks):
    """Embed all chunks and return an in-memory index (cosine via dot product)."""
    vectors = np.asarray(llm.embed([c.text for c in chunks]), dtype=np.float32)
    return Index(chunks=chunks, vectors=_normalize(vectors))


def retrieve(question, index, k=3, threshold=0.0):
    """Return up to k (score, chunk) pairs with cosine score >= threshold."""
    q = np.asarray(llm.embed_query(question), dtype=np.float32)
    q = q / max(float(np.linalg.norm(q)), 1e-12)
    scores = index.vectors @ q
    order = np.argsort(scores)[::-1][:k]
    return [(float(scores[i]), index.chunks[i]) for i in order if scores[i] >= threshold]
