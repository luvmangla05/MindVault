"""Durable, leased semantic-index worker. Run independently from the API."""

import threading
import time
from datetime import timedelta, timezone
from sqlalchemy import select, update, delete, or_
from .db import Session, IndexJob, Document, Embedding, now, uid
from .retrieval import embed, PROFILE, current_profile

BATCH_SIZE = 8
BATCH_PAUSE_SECONDS = 0.5


def tick():
    token = uid()
    with Session() as session:
        job = session.scalar(
            select(IndexJob)
            .where(
                or_(
                    IndexJob.status == "queued",
                    (IndexJob.status == "running")
                    & (IndexJob.claimed_at < now() - timedelta(minutes=10)),
                )
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not job:
            return False
        previous = job.status
        won = session.execute(
            update(IndexJob)
            .where(IndexJob.id == job.id, IndexJob.status == previous)
            .values(status="running", lease=token, claimed_at=now())
        )
        if won.rowcount != 1:
            session.rollback()
            return True
        session.commit()
        job_id = job.id
        owner = job.owner_id
        document_id = job.document_id
        doc = session.scalar(
            select(Document).where(
                Document.id == document_id, Document.owner_id == owner
            )
        )
        if not doc:
            return True
        segments = doc.segments
    try:
        vectors = []
        for offset in range(0, len(segments), BATCH_SIZE):
            vectors.extend(
                embed([s["text"] for s in segments[offset : offset + BATCH_SIZE]])
            )
            with Session() as session:
                updated = session.execute(
                    update(IndexJob)
                    .where(
                        IndexJob.id == job_id,
                        IndexJob.lease == token,
                        IndexJob.status == "running",
                    )
                    .values(claimed_at=now())
                )
                session.commit()
                if updated.rowcount != 1:
                    return True
            if offset + BATCH_SIZE < len(segments):
                time.sleep(BATCH_PAUSE_SECONDS)
        with Session() as session:
            job = session.scalar(
                select(IndexJob)
                .where(IndexJob.id == job_id, IndexJob.lease == token)
                .with_for_update()
            )
            doc = session.scalar(
                select(Document)
                .where(Document.id == document_id, Document.owner_id == owner)
                .with_for_update()
            )
            if not job or not doc or doc.segments != segments:
                return True
            session.execute(
                delete(Embedding).where(
                    Embedding.owner_id == owner, Embedding.document_id == document_id
                )
            )
            profile = current_profile()
            session.add_all(
                [
                    Embedding(
                        owner_id=owner,
                        document_id=document_id,
                        ordinal=i,
                        profile=profile,
                        vector=v,
                    )
                    for i, v in enumerate(vectors)
                ]
            )
            job.status = "ready"
            job.error = None
            session.commit()
    except Exception:
        with Session() as session:
            session.execute(
                update(IndexJob)
                .where(IndexJob.id == job_id, IndexJob.lease == token)
                .values(
                    status="failed",
                    error="Embedding provider failed. Check credentials and retry.",
                )
            )
            session.commit()
    return True


def run_loop(stop_event: threading.Event | None = None):
    while not (stop_event and stop_event.is_set()):
        try:
            did_work = tick()
        except Exception:
            did_work = False
        if not did_work:
            if stop_event:
                stop_event.wait(2)
            else:
                time.sleep(2)


if __name__ == "__main__":
    run_loop()
