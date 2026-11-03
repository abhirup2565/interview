import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.response import build_response

logger = logging.getLogger(__name__)


# ---------- Custom exceptions ----------

class AppException(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    message: str = "Something went wrong"

    def __init__(self, message: str | None = None, data: Any = None, status_code: int | None = None):
        self.message = message or self.message
        self.data = data
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class BadRequestException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    message = "Bad request"


class UnauthorizedException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Unauthorized"


class ForbiddenException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    message = "Forbidden"


class NotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    message = "Resource not found"


class ConflictException(AppException):
    status_code = status.HTTP_409_CONFLICT
    message = "Resource already exists"


# ---------- Handlers ----------

async def app_exception_handler(request: Request, exc: AppException):
    return build_response(status_code=exc.status_code, message=exc.message, data=exc.data)


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return build_response(status_code=exc.status_code, message=str(exc.detail))


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = [
        {
            "field": ".".join(str(loc) for loc in err.get("loc", []) if loc != "body"),
            "message": err.get("msg"),
        }
        for err in exc.errors()
    ]
    return build_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        message="Validation error",
        data=errors,
    )


async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.warning("Integrity error: %s", exc.orig)
    return build_response(
        status_code=status.HTTP_409_CONFLICT,
        message="Duplicate or conflicting record",
    )


async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("Database error")
    return build_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="Database error",
    )


async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error")
    return build_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="Internal server error",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
