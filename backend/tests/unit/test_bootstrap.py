import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import create_db_engine
from app.main import create_app


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "data" / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    return path


def test_migrations_can_run_twice(database):
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    command.upgrade(config, "head")
    command.upgrade(config, "head")

    assert database.is_file()
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_sqlite_pragmas_on_separate_connections(database):
    engine = create_db_engine(Settings().database_url)
    try:
        with engine.connect() as first, engine.connect() as second:
            for connection in (first, second):
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
                assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    finally:
        engine.dispose()


@pytest.fixture
async def client(database):
    app = create_app()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            yield http


@pytest.mark.anyio
async def test_health_and_openapi(client, database):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert database.is_file()
    schema = (await client.get("/openapi.json")).json()
    assert "503" in schema["paths"]["/health"]["get"]["responses"]


@pytest.mark.anyio
async def test_health_reports_unreadable_database(client, database):
    database.write_bytes(b"invalid SQLite database contents")
    response = await client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DB_UNAVAILABLE"
    assert str(database) not in response.text
