"""Column types shared by several models."""

from enum import StrEnum

from sqlalchemy import Enum


def enum_column_type(enum_class: type[StrEnum], name: str | None = None) -> Enum:
    """Store a StrEnum's value (e.g. "PENDING") in a VARCHAR column, with a CHECK
    so the database also rejects unknown values.

    The CHECK is named after the enum unless `name` is given. MySQL check names are
    per database, so a second table using the same enum must pass its own name."""
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )
