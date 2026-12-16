import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import create_db_engine
from app.schemas.errors import ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    status: Literal["ok"]


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine((settings or Settings()).database_url)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Cafe Ordering API", lifespan=lifespan)

    @app.get(
        "/health",
        response_model=HealthResponse,
        responses={503: {"model": ErrorResponse, "description": "Database unavailable"}},
    )
    def health(request: Request) -> HealthResponse | JSONResponse:
        try:
            with request.app.state.engine.connect() as connection:
                connection.exec_driver_sql("SELECT count(*) FROM sqlite_master").scalar_one()
        except SQLAlchemyError:
            logger.exception("Database health check failed")
            body = ErrorResponse(
                error=ErrorDetail(
                    code="DB_UNAVAILABLE", message="Không thể kết nối cơ sở dữ liệu."
                )
            )
            return JSONResponse(status_code=503, content=body.model_dump())
        return HealthResponse(status="ok")

    return app


app = create_app()
