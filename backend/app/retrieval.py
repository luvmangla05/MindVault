import math
from sqlalchemy import select, cast
from pgvector.sqlalchemy import Vector
from .db import Embedding
from .config import settings

PROFILE = "openai:text-embedding-3-small:1536"


def embed(texts):
    from openai import OpenAI

    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is required for semantic indexing")
    response = OpenAI(
        api_key=settings.openai_api_key, timeout=45, max_retries=1
    ).embeddings.create(model="text-embedding-3-small", input=texts, dimensions=1536)
    vectors = [r.embedding for r in sorted(response.data, key=lambda r: r.index)]
    if len(vectors) != len(texts) or any(
        len(v) != 1536 or any(not math.isfinite(n) for n in v) for v in vectors
    ):
        raise ValueError("Invalid embedding response")
    return vectors


def semantic(session, owner, docs, question):
    ids = [d.id for d in docs]
    if not ids:
        return []
    query = select(Embedding).where(
        Embedding.owner_id == owner,
        Embedding.document_id.in_(ids),
        Embedding.profile == PROFILE,
    )
    if session.scalar(query.limit(1)) is None:
        return None
    indexed = set(
        session.scalars(
            select(Embedding.document_id)
            .where(
                Embedding.owner_id == owner,
                Embedding.document_id.in_(ids),
                Embedding.profile == PROFILE,
            )
            .distinct()
        )
    )
    if indexed != set(ids):
        return None
    vector = embed([question])[0]
    if session.bind.dialect.name == "postgresql":
        rows = list(
            session.scalars(
                query.order_by(
                    cast(Embedding.vector, Vector(1536)).cosine_distance(vector)
                ).limit(8)
            )
        )
    else:
        rows = list(session.scalars(query))

        def score(row):
            norm = math.sqrt(
                sum(x * x for x in row.vector) * sum(x * x for x in vector)
            )
            return sum(a * b for a, b in zip(row.vector, vector)) / norm if norm else -1

        rows.sort(key=score, reverse=True)
        rows = rows[:8]
    lookup = {d.id: d for d in docs}
    return [
        {
            "id": i + 1,
            "document_id": r.document_id,
            "title": lookup[r.document_id].title,
            **lookup[r.document_id].segments[r.ordinal],
        }
        for i, r in enumerate(rows)
    ]
