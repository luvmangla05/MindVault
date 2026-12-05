"""Semantic embeddings and durable indexing."""

from alembic import op
from app.db import Embedding, IndexJob

revision = "0002"
down_revision = "0001"


def upgrade():
    Embedding.__table__.create(op.get_bind(), checkfirst=True)
    IndexJob.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    IndexJob.__table__.drop(op.get_bind())
    Embedding.__table__.drop(op.get_bind())
