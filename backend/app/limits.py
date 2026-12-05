import hashlib, time
from sqlalchemy import delete
from .db import Session, RateBucket


def allow(key: str, limit: int, window: int):
    now = int(time.time())
    bucket = now // window
    digest = hashlib.sha256(f"{key}:{bucket}".encode()).hexdigest()
    with Session() as session:
        session.execute(delete(RateBucket).where(RateBucket.expires < now))
        dialect = session.bind.dialect.name
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        statement = insert(RateBucket).values(
            key=digest, count=1, expires=(bucket + 1) * window
        )
        statement = statement.on_conflict_do_update(
            index_elements=[RateBucket.key], set_={"count": RateBucket.count + 1}
        ).returning(RateBucket.count)
        count = session.scalar(statement)
        session.commit()
        return count <= limit
