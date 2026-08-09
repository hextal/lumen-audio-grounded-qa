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


def test_root_serves_the_api_reference(client, monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("<div id=swagger></div>", encoding="utf-8")
    monkeypatch.setattr(app_module.app, "static_folder", str(tmp_path))
    res = client.get("/")
    assert res.status_code == 200
    assert b"<div id=swagger></div>" in res.data


def test_support_serves_the_chat_ui(client, monkeypatch, tmp_path):
    (tmp_path / "support.html").write_text("<div id=app></div>", encoding="utf-8")
    monkeypatch.setattr(app_module.app, "static_folder", str(tmp_path))
    res = client.get("/support")
    assert res.status_code == 200
    assert b"<div id=app></div>" in res.data


@pytest.mark.parametrize("path", ["/", "/support"])
def test_pages_explain_how_to_build_when_the_frontend_is_missing(
    client, monkeypatch, tmp_path, path
):
    monkeypatch.setattr(app_module.app, "static_folder", str(tmp_path))  # empty
    res = client.get(path)
    assert res.status_code == 200
    assert b"npm run build" in res.data


def test_docs_route_is_gone(client):
    """Swagger UI moved to /; the old path is deliberately not kept as an alias."""
    assert client.get("/docs").status_code == 404


def test_root_does_not_accept_post(client):
    """Guards the API contract: / is a page, /ask is the endpoint."""
    assert client.post("/", json={"question": "How long is the return window?"}).status_code == 405


def test_openapi_spec_is_served(client):
    res = client.get("/openapi.yaml")
    assert res.status_code == 200
    assert b"openapi: 3." in res.data


def test_health_reports_real_documents():
    body = app_module.app.test_client().get("/health").get_json()
    assert body["ok"] is True
    assert body["documents_loaded"] == 6
