"""Saved answers, quiz attempts and rate limits."""

from alembic import op
from app.db import ChatEntry, QuizAttempt, RateBucket

revision = "0003"
down_revision = "0002"


def upgrade():
    for table in (ChatEntry, QuizAttempt, RateBucket):
        table.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (RateBucket, QuizAttempt, ChatEntry):
        table.__table__.drop(op.get_bind())
