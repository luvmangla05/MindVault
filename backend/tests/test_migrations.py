import os, subprocess, sys
from sqlalchemy import create_engine, inspect, text


def test_clean_database_upgrade(tmp_path):
    url = "sqlite:///" + str(tmp_path / "migration.db")
    env = {**os.environ, "DATABASE_URL": url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    engine = create_engine(url)
    assert {
        "users",
        "documents",
        "embeddings",
        "index_jobs",
        "chat_entries",
        "quiz_attempts",
    }.issubset(inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert (
            connection.scalar(text("select version_num from alembic_version")) == "0003"
        )
