import logging
from contextlib import asynccontextmanager
from typing import Literal

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import BACKEND_DIR, Settings
from app.core.errors import error_response, register_error_handlers
from app.db.session import create_db_engine
from app.schemas.errors import ErrorResponse

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    status: Literal["ok"]


def migration_head() -> str | None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head()


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine((settings or Settings()).database_url)
        app.state.engine = engine
        app.state.migration_head = migration_head()
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Cafe Ordering API",
        lifespan=lifespan,
        # Document the shared error body for validation errors instead of FastAPI's default.
        responses={422: {"model": ErrorResponse, "description": "Validation error"}},
    )
    register_error_handlers(app)

    @app.get(
        "/health",
        response_model=HealthResponse,
        responses={
            503: {"model": ErrorResponse, "description": "Database unavailable or not migrated"}
        },
    )
    def health(request: Request) -> HealthResponse | JSONResponse:
        try:
            with request.app.state.engine.connect() as connection:
                current = MigrationContext.configure(connection).get_current_revision()
        except SQLAlchemyError:
            logger.exception("Database health check failed")
            return error_response(503, "DB_UNAVAILABLE", "Không thể kết nối cơ sở dữ liệu.")

        expected = request.app.state.migration_head
        if current != expected:
            logger.error("Database revision %s does not match migration head %s", current, expected)
            return error_response(
                503, "DB_NOT_MIGRATED", "Cơ sở dữ liệu chưa được cập nhật phiên bản mới nhất."
            )
        return HealthResponse(status="ok")

    return app


app = create_app()
