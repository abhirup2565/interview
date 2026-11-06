from typing import Any, Generic, TypeVar

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Shape of every API response (used for OpenAPI docs)."""

    status_code: int
    message: str
    data: T | None = None
    total_records: int | None = None  # only present when data is a list


class APIResult:
    """Return this from an endpoint to override the message/status code,
    or to give the real total for a paginated list."""

    def __init__(
        self,
        data: Any = None,
        message: str | None = None,
        status_code: int | None = None,
        total_records: int | None = None,
    ):
        self.data = data
        self.message = message
        self.status_code = status_code
        self.total_records = total_records


def build_response(
    *,
    status_code: int,
    message: str,
    data: Any = None,
    total_records: int | None = None,
) -> JSONResponse:
    encoded = jsonable_encoder(data)
    body: dict[str, Any] = {
        "status_code": status_code,
        "message": message,
        "data": encoded,
    }
    if isinstance(encoded, list):
        body["total_records"] = total_records if total_records is not None else len(encoded)
    return JSONResponse(status_code=status_code, content=body)
