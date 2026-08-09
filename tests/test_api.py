import pytest

import app as app_module
import llm

FAKE_DOCS = [
    ("refunds.md", "# Returns\n\nrefund policy text"),
    ("warranty.md", "# Warranty\n\nwarranty policy text"),
]


@pytest.fixture
def client(monkeypatch, fake_embeddings):
    monkeypatch.setattr(app_module, "DOCUMENTS", FAKE_DOCS)
    monkeypatch.setattr(app_module, "_index", None)  # rebuild index with fake vectors
    monkeypatch.setattr(app_module, "THRESHOLD", 0.8)
    monkeypatch.setattr(app_module, "_hits", {})  # fresh rate-limit window per test
    return app_module.app.test_client()


def test_grounded_answer_includes_source(client, monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda s, u: "The return window is 30 days.")
    res = client.post("/ask", json={"question": "How long is the refund window?"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["answer"] == "The return window is 30 days."
    assert "refunds.md" in body["sources"]


def test_sentinel_reply_becomes_refusal_with_empty_sources(client, monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda s, u: "NOT_IN_KB")
    res = client.post("/ask", json={"question": "refund for my student discount?"})
    body = res.get_json()
    assert body["sources"] == []
    assert "NOT_IN_KB" not in body["answer"]


def test_weak_retrieval_refuses_without_calling_llm(client, monkeypatch):
    def boom(s, u):
        raise AssertionError("LLM must not be called when retrieval is below threshold")

    monkeypatch.setattr(llm, "complete", boom)
    res = client.post("/ask", json={"question": "What is the capital of France?"})
    body = res.get_json()
    assert res.status_code == 200
    assert body["sources"] == []
    assert body["answer"]


def test_empty_question_is_400(client):
    assert client.post("/ask", json={}).status_code == 400


def test_llm_failure_is_502(client, monkeypatch):
    def fail(s, u):
        raise llm.LLMError("provider down")

    monkeypatch.setattr(llm, "complete", fail)
    res = client.post("/ask", json={"question": "How long is the refund window?"})
    assert res.status_code == 502


def test_rate_limit_returns_429_once_the_window_is_spent(client, monkeypatch):
    monkeypatch.setattr(app_module, "RATE_LIMIT", 2)
    monkeypatch.setattr(llm, "complete", lambda s, u: "The return window is 30 days.")
    def ask():
        return client.post("/ask", json={"question": "How long is the refund window?"})

    assert ask().status_code == 200
    assert ask().status_code == 200
    assert ask().status_code == 429


def test_home_serves_the_chat_ui(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Lumen Audio" in res.data


def test_health_reports_real_documents():
    body = app_module.app.test_client().get("/health").get_json()
    assert body["ok"] is True
    assert body["documents_loaded"] == 6
