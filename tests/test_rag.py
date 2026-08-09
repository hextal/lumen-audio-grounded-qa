import rag


def make_index(fake_docs):
    return rag.build_index(rag.chunk_documents(fake_docs))


def test_chunk_documents_keeps_source_and_title():
    docs = [("refunds.md", "# Returns\n\nfirst paragraph here\n\nsecond paragraph here")]
    chunks = rag.chunk_documents(docs)
    assert [c.source for c in chunks] == ["refunds.md", "refunds.md"]
    assert chunks[0].text == "Returns: first paragraph here"
    assert chunks[1].text == "Returns: second paragraph here"


def test_chunk_documents_without_heading():
    chunks = rag.chunk_documents([("a.md", "just a bare paragraph")])
    assert chunks[0].text == "just a bare paragraph"


def test_retrieve_ranks_matching_topic_first(fake_embeddings):
    index = make_index(
        [
            ("refunds.md", "# Returns\n\nrefund policy text"),
            ("warranty.md", "# Warranty\n\nwarranty policy text"),
            ("shipping.md", "# Shipping\n\nshipping policy text"),
        ]
    )
    hits = rag.retrieve("how do I get a refund?", index, k=2, threshold=0.0)
    assert hits[0][1].source == "refunds.md"
    assert hits[0][0] > hits[1][0]


def test_retrieve_threshold_filters_weak_matches(fake_embeddings):
    index = make_index([("refunds.md", "# Returns\n\nrefund policy text")])
    assert rag.retrieve("completely unrelated question", index, k=3, threshold=0.8) == []


def test_retrieve_respects_k(fake_embeddings):
    docs = [(f"doc{i}.md", f"# T{i}\n\nrefund text {i}") for i in range(5)]
    assert len(rag.retrieve("refund?", make_index(docs), k=2, threshold=0.0)) == 2
