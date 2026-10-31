"""Column types shared by several models."""

from enum import StrEnum

from sqlalchemy import Enum


def enum_column_type(enum_class: type[StrEnum]) -> Enum:
    """Store a StrEnum's value (e.g. "PENDING") in a VARCHAR column, with a CHECK
    so the database also rejects unknown values."""
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )
