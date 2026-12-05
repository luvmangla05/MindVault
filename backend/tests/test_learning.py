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
