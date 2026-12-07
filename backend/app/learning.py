from pydantic import BaseModel, Field, ConfigDict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from .db import db, Artifact, QuizAttempt


def router(current):
    routes = APIRouter(prefix="/api/v1")

    @routes.get("/artifacts")
    def list_artifacts(document_id: str, owner=Depends(current), session=Depends(db)):
        rows = session.scalars(
            select(Artifact).where(
                Artifact.owner_id == owner, Artifact.document_id == document_id
            )
        )
        return [
            {"id": r.id, "kind": r.kind, "content": public_content(r)} for r in rows
        ]

    @routes.post("/quizzes/{id}/attempts")
    def grade(id: str, body: Attempt, owner=Depends(current), session=Depends(db)):
        artifact = session.scalar(
            select(Artifact).where(
                Artifact.id == id, Artifact.owner_id == owner, Artifact.kind == "quiz"
            )
        )
        if not artifact:
            raise HTTPException(404, "Quiz not found")
        questions = artifact.content["questions"]
        if len(body.answers) != len(questions) or any(
            a not in range(4) for a in body.answers
        ):
            raise HTTPException(422, "Answer each question once")
        score = sum(a == q["answer"] for a, q in zip(body.answers, questions))
        attempt = QuizAttempt(
            owner_id=owner, artifact_id=id, answers=body.answers, score=score
        )
        session.add(attempt)
        session.commit()
        return {
            "id": attempt.id,
            "correct_count": score,
            "question_count": len(questions),
            "results": [
                {
                    "answer": q["answer"],
                    "explanation": q["explanation"],
                    "citations": q["citations"],
                }
                for q in questions
            ],
        }

    return routes


class Attempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[int] = Field(min_length=1, max_length=10)


def public_content(artifact):
    if artifact.kind != "quiz":
        content = artifact.content
        if artifact.kind == "summary" and "citations" in content:
            cited = set(content["citations"])
            return {
                **content,
                "sources": [
                    s for s in content.get("sources", []) if s.get("id") in cited
                ],
            }
        return content
    return {
        **artifact.content,
        "questions": [
            {k: v for k, v in q.items() if k not in ("answer", "explanation")}
            for q in artifact.content["questions"]
        ],
    }
