from typing import Annotated, Any

from pydantic import BeforeValidator, StringConstraints


def _normalize_code(value: Any) -> Any:
    return value.strip().upper() if isinstance(value, str) else value


# Action / resource codes are stored upper-case, e.g. "READ", "USER_ROLE".
# Normalised before validation so " read " is accepted as "READ".
Code = Annotated[
    str,
    BeforeValidator(_normalize_code),
    StringConstraints(min_length=1, max_length=50, pattern=r"^[A-Z][A-Z0-9_]*$"),
]
