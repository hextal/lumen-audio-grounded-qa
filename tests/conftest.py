"""Deterministic fake embeddings so tests need no model download or API key.

Each text maps to a fixed 4-dim direction based on which topic word it contains,
so cosine similarity is 1.0 for same-topic text pairs and lower otherwise.
"""

import numpy as np
import pytest

import llm

_TOPICS = ["refund", "warranty", "shipping", "cancel"]


def fake_vector(text):
    vec = np.full(len(_TOPICS), 0.1)
    for i, topic in enumerate(_TOPICS):
        if topic in text.lower():
            vec[i] = 1.0
    return (vec / np.linalg.norm(vec)).tolist()


@pytest.fixture
def fake_embeddings(monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [fake_vector(t) for t in texts])
    monkeypatch.setattr(llm, "embed_query", fake_vector)
