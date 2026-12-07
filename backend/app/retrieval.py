import math
from sqlalchemy import select, cast
from pgvector.sqlalchemy import Vector
from .ai import retry_on_rate_limit
from .db import Embedding
from .config import settings


def embedding_model_name() -> str:
    if (
        settings.embedding_provider == "openai"
        and settings.embedding_model == "gemini-embedding-001"
    ):
        return "text-embedding-3-small"
    return settings.embedding_model


def current_profile() -> str:
    return f"{settings.embedding_provider}:{embedding_model_name()}:1536"


PROFILE = current_profile()


def embed(texts, task_type="RETRIEVAL_DOCUMENT"):
    if not texts:
        return []
    if settings.embedding_provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required for semantic indexing")
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key)
        response = retry_on_rate_limit(
            lambda: client.models.embed_content(
                model=embedding_model_name(),
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=1536,
                ),
            )
        )
        vectors = [list(e.values or []) for e in (response.embeddings or [])]
    elif settings.embedding_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for semantic indexing")
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, timeout=45, max_retries=1)
        response = retry_on_rate_limit(
            lambda: client.embeddings.create(
                model=embedding_model_name(), input=texts, dimensions=1536
            )
        )
        vectors = [r.embedding for r in sorted(response.data, key=lambda r: r.index)]
    else:
        raise ValueError("Unsupported embedding provider")

    if len(vectors) != len(texts) or any(
        len(v) != 1536 or any(not math.isfinite(n) for n in v) for v in vectors
    ):
        raise ValueError("Invalid embedding response")
    return vectors


def indexed_document_ids(session, owner: str, docs: list) -> set[str]:
    ids = [d.id for d in docs]
    if not ids:
        return set()
    profile = current_profile()
    return set(
        session.scalars(
            select(Embedding.document_id)
            .where(
                Embedding.owner_id == owner,
                Embedding.document_id.in_(ids),
                Embedding.profile == profile,
            )
            .distinct()
        )
    )


def semantic(session, owner, docs, question):
    ids = [d.id for d in docs]
    if not ids:
        return []
    indexed = indexed_document_ids(session, owner, docs)
    if not indexed:
        return None
    profile = current_profile()
    query = select(Embedding).where(
        Embedding.owner_id == owner,
        Embedding.document_id.in_(indexed),
        Embedding.profile == profile,
    )
    vector = embed([question], task_type="RETRIEVAL_QUERY")[0]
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
