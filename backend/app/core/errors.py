from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.errors import ErrorDetail, ErrorResponse

_DEFAULT_ERRORS = {
    404: ("NOT_FOUND", "Không tìm thấy tài nguyên."),
    405: ("METHOD_NOT_ALLOWED", "Phương thức không được hỗ trợ."),
}

# Prefixes FastAPI puts in front of the field path; the client only needs the field name.
_LOCATION_PREFIXES = {"body", "query", "path", "header", "cookie"}


def error_response(
    status_code: int,
    code: str,
    message: str,
    field: str | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, field=field))
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)


async def _http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    default_code, default_message = _DEFAULT_ERRORS.get(
        exc.status_code, (f"HTTP_{exc.status_code}", HTTPStatus(exc.status_code).phrase)
    )
    # Keep a custom detail from `raise HTTPException(404, detail="...")`, not the stock phrase.
    custom = isinstance(exc.detail, str) and exc.detail != HTTPStatus(exc.status_code).phrase
    message = exc.detail if custom else default_message
    return error_response(exc.status_code, default_code, message, headers=exc.headers)


async def _validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    location = [str(part) for part in first.get("loc", ())]
    if location and location[0] in _LOCATION_PREFIXES:
        location = location[1:]
    return error_response(
        422,
        "VALIDATION_ERROR",
        "Dữ liệu không hợp lệ.",
        field=".".join(location) or None,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
