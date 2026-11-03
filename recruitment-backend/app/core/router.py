"""APIRouter that wraps every endpoint result in the standard response:

    {"status_code": ..., "message": ..., "data": ..., "total_records": ...}

`total_records` is only included when `data` is a list.

Usage:
    router = StandardAPIRouter(prefix="/items", tags=["Items"])

    @router.get("", response_model=list[ItemOut], message="Items fetched")
    def list_items(): ...

Endpoints can return plain data, or an `APIResult` to override the message,
status code, or total_records (e.g. the full count for a paginated list).
Returning a starlette `Response` skips the wrapping.
"""

import inspect
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.datastructures import DefaultPlaceholder
from pydantic import TypeAdapter

from app.core.response import APIResponse, APIResult, build_response

DEFAULT_MESSAGES = {
    "GET": "Data fetched successfully",
    "POST": "Created successfully",
    "PUT": "Updated successfully",
    "PATCH": "Updated successfully",
    "DELETE": "Deleted successfully",
}

_WRAPPED_FLAG = "__standard_response__"


class StandardAPIRouter(APIRouter):
    def get(self, path: str, *, message: str | None = None, **kwargs: Any):
        return self._route(path, ["GET"], message, **kwargs)

    def post(self, path: str, *, message: str | None = None, **kwargs: Any):
        return self._route(path, ["POST"], message, **kwargs)

    def put(self, path: str, *, message: str | None = None, **kwargs: Any):
        return self._route(path, ["PUT"], message, **kwargs)

    def patch(self, path: str, *, message: str | None = None, **kwargs: Any):
        return self._route(path, ["PATCH"], message, **kwargs)

    def delete(self, path: str, *, message: str | None = None, **kwargs: Any):
        return self._route(path, ["DELETE"], message, **kwargs)

    def _route(self, path: str, methods: list[str], message: str | None, **kwargs: Any):
        def decorator(func: Callable) -> Callable:
            self.add_api_route(path, func, methods=methods, message=message, **kwargs)
            return func

        return decorator

    def add_api_route(self, path: str, endpoint: Callable, *, message: str | None = None, **kwargs: Any):
        # Already wrapped (e.g. when this router is included into another one).
        if getattr(endpoint, _WRAPPED_FLAG, False):
            return super().add_api_route(path, endpoint, **kwargs)

        methods = kwargs.get("methods") or ["GET"]
        method = next(iter(methods)).upper()
        status_code = kwargs.get("status_code") or 200
        message = message or DEFAULT_MESSAGES.get(method, "Success")

        signature = inspect.signature(endpoint, eval_str=True)
        data_model = self._resolve_data_model(kwargs.get("response_model"), signature)

        kwargs["response_model"] = APIResponse[data_model] if data_model is not None else APIResponse[Any]
        wrapper = self._wrap(endpoint, signature, data_model, message, status_code)
        return super().add_api_route(path, wrapper, **kwargs)

    @staticmethod
    def _resolve_data_model(response_model: Any, signature: inspect.Signature) -> Any:
        if response_model is not None and not isinstance(response_model, DefaultPlaceholder):
            return response_model
        annotation = signature.return_annotation
        if annotation is inspect.Signature.empty or annotation is None:
            return None
        if inspect.isclass(annotation) and issubclass(annotation, (APIResult, Response)):
            return None
        return annotation

    @staticmethod
    def _wrap(
        endpoint: Callable,
        signature: inspect.Signature,
        data_model: Any,
        message: str,
        status_code: int,
    ) -> Callable:
        is_async = inspect.iscoroutinefunction(endpoint)
        adapter = TypeAdapter(data_model) if data_model not in (None, Any) else None

        async def wrapper(*args: Any, **kwargs: Any):
            if is_async:
                result = await endpoint(*args, **kwargs)
            else:
                result = await run_in_threadpool(endpoint, *args, **kwargs)

            if isinstance(result, Response):
                return result

            msg, code, total = message, status_code, None
            if isinstance(result, APIResult):
                msg = result.message or msg
                code = result.status_code or code
                total = result.total_records
                result = result.data

            if adapter is not None and result is not None:
                validated = adapter.validate_python(result, from_attributes=True)
                result = adapter.dump_python(validated, mode="json")

            return build_response(status_code=code, message=msg, data=result, total_records=total)

        # Let FastAPI see the original parameters (for dependencies, query params, body...).
        wrapper.__signature__ = signature.replace(return_annotation=inspect.Signature.empty)
        wrapper.__name__ = endpoint.__name__
        wrapper.__qualname__ = endpoint.__qualname__
        wrapper.__doc__ = endpoint.__doc__
        wrapper.__module__ = endpoint.__module__
        setattr(wrapper, _WRAPPED_FLAG, True)
        return wrapper
