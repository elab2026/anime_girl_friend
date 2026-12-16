import sqlite3
from pathlib import Path
from typing import Literal

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from httpx import ASGITransport, AsyncClient

from app.core.config import BACKEND_DIR, Settings
from app.db.base import Base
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

    head = ScriptDirectory.from_config(config).get_current_head()
    engine = create_db_engine(Settings().database_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            assert context.get_current_revision() == head
            # Models declared on Base but missing from a migration show up here.
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def test_relative_database_url_resolves_from_backend_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/cafe.db")
    expected = (BACKEND_DIR / "data" / "cafe.db").resolve().as_posix()
    assert Settings().database_url == f"sqlite:///{expected}"


def test_engine_accepts_explicit_pysqlite_driver(database):
    engine = create_db_engine(f"sqlite+pysqlite:///{database.as_posix()}")
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        engine.dispose()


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
    error_response = schema["paths"]["/health"]["get"]["responses"]["503"]
    assert error_response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }


@pytest.mark.anyio
async def test_health_reports_unreadable_database(client, database):
    database.write_bytes(b"invalid SQLite database contents")
    response = await client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DB_UNAVAILABLE"
    assert str(database) not in response.text


@pytest.mark.anyio
async def test_health_reports_unmigrated_database(client, database):
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.execute("INSERT INTO alembic_version VALUES ('not_the_head')")
        connection.commit()
    finally:
        connection.close()

    response = await client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DB_NOT_MIGRATED"


@pytest.mark.anyio
async def test_not_found_and_method_not_allowed_use_error_format(client):
    response = await client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "NOT_FOUND", "message": "Không tìm thấy tài nguyên.", "field": None}
    }

    response = await client.post("/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["allow"] == "GET"


@pytest.mark.anyio
async def test_validation_error_uses_error_format(database):
    app = create_app()

    @app.get("/items/{item_id}")
    def read_item(item_id: int, size: Literal["S", "M", "L"] = "M") -> dict:
        return {"item_id": item_id, "size": size}

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            response = await http.get("/items/1", params={"size": "XL"})
            schema = (await http.get("/openapi.json")).json()

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "VALIDATION_ERROR",
        "message": "Dữ liệu không hợp lệ.",
        "field": "size",
    }
    error_response = schema["paths"]["/items/{item_id}"]["get"]["responses"]["422"]
    assert error_response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }
