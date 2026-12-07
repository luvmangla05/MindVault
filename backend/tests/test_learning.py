from tests.test_api import client
from app.db import Session, Artifact, Document, IndexJob, Embedding
from sqlalchemy import select
from app.ai import validate_output
import pytest


def test_citation_rejection():
    with pytest.raises(ValueError):
        validate_output("answer", {"answer": "Fact", "citations": [99]}, [{"id": 1}])
    assert (
        validate_output(
            "answer", {"answer": "Insufficient evidence", "citations": []}, []
        )["citations"]
        == []
    )


def test_quiz_answers_hidden_and_graded():
    c = client("learning@example.com")
    doc = c.post(
        "/api/v1/notes", json={"title": "Lesson", "body": "Study source"}
    ).json()
    with Session() as session:
        source = session.get(Document, doc["id"])
        artifact = Artifact(
            owner_id=source.owner_id,
            document_id=source.id,
            kind="quiz",
            content={
                "questions": [
                    {
                        "question": "Which?",
                        "choices": ["A", "B", "C", "D"],
                        "answer": 2,
                        "explanation": "C is supported",
                        "citations": [1],
                    }
                ]
            },
        )
        session.add(artifact)
        session.commit()
        id = artifact.id
    data = c.get("/api/v1/artifacts", params={"document_id": doc["id"]}).json()
    assert "answer" not in data[0]["content"]["questions"][0]
    result = c.post("/api/v1/quizzes/" + id + "/attempts", json={"answers": [2]})
    assert result.json()["correct_count"] == 1
    assert (
        c.post("/api/v1/quizzes/" + id + "/attempts", json={"answers": [5]}).status_code
        == 422
    )


def test_url_private_addresses(monkeypatch):
    from app import url_import

    monkeypatch.setattr(
        url_import.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 80))],
    )
    with pytest.raises(ValueError):
        url_import.public_addresses("evil.example", 80)
    with pytest.raises(ValueError):
        url_import.fetch_text("file:///etc/passwd")


def test_note_edit_preserves_unoverlapped_source_and_purges_artifacts():
    c = client("edit@example.com")
    original = "A long source passage. " * 200
    doc = c.post("/api/v1/notes", json={"title": "Long note", "body": original}).json()
    path = "/api/v1/documents/" + doc["id"]
    assert c.get(path).json()["body"] == original
    with Session() as session:
        source = session.get(Document, doc["id"])
        session.add(
            Artifact(
                owner_id=source.owner_id,
                document_id=source.id,
                kind="summary",
                content={"answer": "Old summary", "citations": []},
            )
        )
        session.commit()
    assert (
        c.put(
            path + "/note", json={"title": "Updated", "body": "New version"}
        ).status_code
        == 200
    )
    assert c.get(path).json()["body"] == "New version"
    assert c.get("/api/v1/artifacts", params={"document_id": doc["id"]}).json() == []


def test_upload_and_unconfigured_ai_fail_honestly():
    c = client("files@example.com")
    result = c.post(
        "/api/v1/uploads",
        files={"file": ("note.txt", b"A source about trees.", "text/plain")},
    )
    assert result.status_code == 201
    assert (
        c.post(
            "/api/v1/uploads",
            files={"file": ("bad.exe", b"Not supported", "application/octet-stream")},
        ).status_code
        == 422
    )
    assert (
        c.post("/api/v1/ask", json={"question": "What about trees?"}).status_code == 503
    )


def test_worker_publishes_and_delete_removes_vectors(monkeypatch):
    from app import worker

    c = client("vector@example.com")
    doc = c.post(
        "/api/v1/notes", json={"title": "Indexed", "body": "Source text"}
    ).json()
    with Session() as session:
        source = session.get(Document, doc["id"])
        session.add(IndexJob(owner_id=source.owner_id, document_id=source.id))
        session.commit()
    monkeypatch.setattr(
        worker, "embed", lambda texts: [[1.0] + [0.0] * 1535 for t in texts]
    )
    assert worker.tick()
    assert (
        c.get("/api/v1/documents/" + doc["id"] + "/index").json()["status"] == "ready"
    )
    assert c.delete("/api/v1/documents/" + doc["id"]).status_code == 200
    with Session() as session:
        assert (
            session.scalar(select(Embedding).where(Embedding.document_id == doc["id"]))
            is None
        )


def test_gemini_embed_uses_task_types_dimensionality_and_validates(monkeypatch):
    from types import SimpleNamespace
    import google.genai as genai
    from app import retrieval
    from app.config import settings

    calls = []

    class FakeModels:
        def embed_content(self, *, model, contents, config):
            calls.append((model, contents, config))
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=[1.0] + [0.0] * 1535) for _ in contents
                ]
            )

    monkeypatch.setattr(settings, "embedding_provider", "gemini")
    monkeypatch.setattr(settings, "embedding_model", "gemini-embedding-001")
    monkeypatch.setattr(settings, "gemini_api_key", "fake-gemini-key")
    monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(models=FakeModels()))

    assert retrieval.current_profile() == "gemini:gemini-embedding-001:1536"
    vectors = retrieval.embed(["chunk one", "chunk two"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 1536
    assert calls[0][0] == "gemini-embedding-001"
    assert calls[0][2].task_type == "RETRIEVAL_DOCUMENT"
    assert calls[0][2].output_dimensionality == 1536

    c = client("semantic-gem@example.com")
    doc = c.post(
        "/api/v1/notes", json={"title": "Gem", "body": "Gemini embedding test"}
    ).json()
    with Session() as session:
        source = session.get(Document, doc["id"])
        session.add(
            Embedding(
                owner_id=source.owner_id,
                document_id=source.id,
                ordinal=0,
                profile=retrieval.current_profile(),
                vector=[1.0] + [0.0] * 1535,
            )
        )
        session.commit()
        found = retrieval.semantic(session, source.owner_id, [source], "query text")
    assert len(found) == 1
    assert calls[1][2].task_type == "RETRIEVAL_QUERY"
    assert calls[1][2].output_dimensionality == 1536

    class BadLengthModels:
        def embed_content(self, *, model, contents, config):
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0, 2.0])])

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=BadLengthModels())
    )
    with pytest.raises(ValueError, match="Invalid embedding response"):
        retrieval.embed(["bad length"])

    class BadNanModels:
        def embed_content(self, *, model, contents, config):
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[float("nan")] + [0.0] * 1535)]
            )

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=BadNanModels())
    )
    with pytest.raises(ValueError, match="Invalid embedding response"):
        retrieval.embed(["bad nan"])


def test_openai_embedding_provider_option(monkeypatch):
    from types import SimpleNamespace
    import openai
    from app import retrieval
    from app.config import settings

    seen = []

    class FakeEmbeddings:
        def create(self, *, model, input, dimensions):
            seen.append((model, input, dimensions))
            return SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[0.5] * 1536)]
            )

    monkeypatch.setattr(settings, "embedding_provider", "openai")
    monkeypatch.setattr(settings, "embedding_model", "gemini-embedding-001")
    monkeypatch.setattr(settings, "openai_api_key", "fake-openai-key")
    monkeypatch.setattr(
        openai,
        "OpenAI",
        lambda **kwargs: SimpleNamespace(embeddings=FakeEmbeddings()),
    )

    assert retrieval.current_profile() == "openai:text-embedding-3-small:1536"
    vectors = retrieval.embed(["hello"])
    assert len(vectors) == 1
    assert seen == [("text-embedding-3-small", ["hello"], 1536)]


def test_index_document_requires_configured_embedding_provider_key(monkeypatch):
    from app.config import settings

    c = client("index-key@example.com")
    doc = c.post("/api/v1/notes", json={"title": "Doc", "body": "Body"}).json()
    path = "/api/v1/documents/" + doc["id"] + "/index"

    monkeypatch.setattr(settings, "embedding_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "sk-unused")
    res = c.post(path)
    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["detail"]

    monkeypatch.setattr(settings, "gemini_api_key", "gem-key")
    monkeypatch.setattr(settings, "openai_api_key", "")
    assert c.post(path).status_code == 202

    monkeypatch.setattr(settings, "embedding_provider", "openai")
    res_openai = c.post(path)
    assert res_openai.status_code == 503
    assert "OPENAI_API_KEY" in res_openai.json()["detail"]
    assert c.delete("/api/v1/documents/" + doc["id"]).status_code == 200


def test_gemini_generate_passes_schema_and_drops_unknown_keys(monkeypatch):
    import json
    from types import SimpleNamespace
    import google.genai as genai
    from app import ai
    from app.config import settings

    configs = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            configs.append(config)
            if config["response_schema"] is ai.QUIZ_RESPONSE_SCHEMA:
                payload = {
                    "extra_root": "drop-me",
                    "questions": [
                        {
                            "question": f"Q{i}?",
                            "choices": ["A", "B", "C", "D"],
                            "answer": 0,
                            "explanation": "Supported",
                            "citations": [1],
                            "extra_q": True,
                        }
                        for i in range(5)
                    ],
                }
            else:
                payload = {
                    "answer": "Grounded answer",
                    "citations": [1],
                    "confidence": 0.99,
                }
            return SimpleNamespace(text=json.dumps(payload))

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_model", "gemini-2.5-flash")
    monkeypatch.setattr(settings, "gemini_api_key", "fake-gemini-key")
    monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(models=FakeModels()))

    evidence = [{"id": 1, "text": "Evidence snippet"}]
    ans = ai.generate("answer", "Question?", evidence)
    assert ans == {"answer": "Grounded answer", "citations": [1]}
    assert configs[0]["response_mime_type"] == "application/json"
    assert configs[0]["response_schema"] is ai.ANSWER_RESPONSE_SCHEMA

    quiz = ai.generate("quiz", "Make a quiz", evidence)
    assert len(quiz["questions"]) == 5
    assert "extra_root" not in quiz
    assert "extra_q" not in quiz["questions"][0]
    assert configs[1]["response_schema"] is ai.QUIZ_RESPONSE_SCHEMA


def test_rate_limit_retries_up_to_three_tries(monkeypatch):
    import json
    import time
    from types import SimpleNamespace
    import google.genai as genai
    from app import ai, retrieval
    from app.config import settings

    class FakeRateLimitError(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    sleeps = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "embedding_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "fake-gemini-key")

    attempts = {"gen": 0, "emb": 0}

    class FlakyGenModels:
        def generate_content(self, *, model, contents, config):
            attempts["gen"] += 1
            if attempts["gen"] < 3:
                raise FakeRateLimitError("429 RESOURCE_EXHAUSTED")
            return SimpleNamespace(
                text=json.dumps({"answer": "Recovered", "citations": [1]})
            )

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=FlakyGenModels())
    )
    out = ai.generate("answer", "Q?", [{"id": 1, "text": "src"}])
    assert out["answer"] == "Recovered"
    assert attempts["gen"] == 3
    assert sleeps == [1.0, 2.0]

    sleeps.clear()

    class Always429Models:
        def generate_content(self, *, model, contents, config):
            raise FakeRateLimitError("429 RESOURCE_EXHAUSTED")

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=Always429Models())
    )
    with pytest.raises(FakeRateLimitError):
        ai.generate("answer", "Q?", [{"id": 1, "text": "src"}])
    assert sleeps == [1.0, 2.0]

    sleeps.clear()

    class FlakyEmbedModels:
        def embed_content(self, *, model, contents, config):
            attempts["emb"] += 1
            if attempts["emb"] < 3:
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[1.0] + [0.0] * 1535)]
            )

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=FlakyEmbedModels())
    )
    vecs = retrieval.embed(["hello"])
    assert len(vecs) == 1
    assert attempts["emb"] == 3
    assert sleeps == [1.0, 2.0]

    sleeps.clear()

    class FatalModels:
        def generate_content(self, *, model, contents, config):
            raise RuntimeError("Invalid API key")

    monkeypatch.setattr(
        genai, "Client", lambda api_key: SimpleNamespace(models=FatalModels())
    )
    with pytest.raises(RuntimeError, match="Invalid API key"):
        ai.generate("answer", "Q?", [{"id": 1, "text": "src"}])
    assert sleeps == []


def test_worker_batches_and_pauses(monkeypatch):
    from app import worker, retrieval

    c = client("batch-worker@example.com")
    doc = c.post("/api/v1/notes", json={"title": "Many", "body": "seed"}).json()
    with Session() as session:
        source = session.get(Document, doc["id"])
        source.segments = [
            {"text": f"Segment {i}", "location": f"p{i}"} for i in range(10)
        ]
        session.add(IndexJob(owner_id=source.owner_id, document_id=source.id))
        session.commit()

    batches = []
    pauses = []

    def fake_embed(texts):
        batches.append(len(texts))
        return [[1.0] + [0.0] * 1535 for _ in texts]

    monkeypatch.setattr(worker, "embed", fake_embed)
    monkeypatch.setattr(worker.time, "sleep", lambda s: pauses.append(s))
    assert worker.tick()
    assert batches == [worker.BATCH_SIZE, 10 - worker.BATCH_SIZE]
    assert pauses == [worker.BATCH_PAUSE_SECONDS]
    assert (
        c.get("/api/v1/documents/" + doc["id"] + "/index").json()["status"] == "ready"
    )
    with Session() as session:
        rows = list(
            session.scalars(select(Embedding).where(Embedding.document_id == doc["id"]))
        )
        assert len(rows) == 10
        assert all(r.profile == retrieval.current_profile() for r in rows)


def test_ask_only_tracks_cited_documents_for_purge(monkeypatch):
    from app import main
    from app.db import ChatEntry

    c = client("ask-purge@example.com")
    cited = c.post(
        "/api/v1/notes", json={"title": "Cited", "body": "Quantum entanglement basics"}
    ).json()
    uncited = c.post(
        "/api/v1/notes", json={"title": "Uncited", "body": "Sourdough bread recipe"}
    ).json()

    def fake_generate(task, question, sources):
        target = next(s for s in sources if s["document_id"] == cited["id"])
        return {"answer": "Based on the cited note.", "citations": [target["id"]]}

    monkeypatch.setattr(main, "generate", fake_generate)
    res = c.post("/api/v1/ask", json={"question": "Explain entanglement"})
    assert res.status_code == 200
    assert [s["document_id"] for s in res.json()["sources"]] == [cited["id"]]

    with Session() as session:
        entry = session.scalar(
            select(ChatEntry).where(ChatEntry.question == "Explain entanglement")
        )
        assert entry is not None
        assert entry.source_ids == [cited["id"]]

    assert c.delete("/api/v1/documents/" + uncited["id"]).status_code == 200
    history = c.get("/api/v1/history").json()
    assert len(history) == 1
    assert history[0]["question"] == "Explain entanglement"

    assert c.delete("/api/v1/documents/" + cited["id"]).status_code == 200
    assert c.get("/api/v1/history").json() == []


def test_summary_returns_only_cited_sources(monkeypatch):
    from app import main

    c = client("summary-cited@example.com")
    doc = c.post("/api/v1/notes", json={"title": "Multi", "body": "seed"}).json()
    with Session() as session:
        source = session.get(Document, doc["id"])
        source.segments = [
            {"text": "First chunk", "location": "p1"},
            {"text": "Second chunk", "location": "p2"},
            {"text": "Third chunk", "location": "p3"},
        ]
        source.text = "First chunk\nSecond chunk\nThird chunk"
        session.commit()

    monkeypatch.setattr(
        main,
        "generate",
        lambda task, question, sources: {
            "answer": "Summary from second chunk.",
            "citations": [2],
        },
    )
    res = c.post("/api/v1/documents/" + doc["id"] + "/generate/summary")
    assert res.status_code == 200
    content = res.json()["content"]
    assert content["citations"] == [2]
    assert [s["id"] for s in content["sources"]] == [2]

    listed = c.get("/api/v1/artifacts", params={"document_id": doc["id"]}).json()
    assert len(listed) == 1
    assert [s["id"] for s in listed[0]["content"]["sources"]] == [2]
