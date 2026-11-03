"""Schema pieces shared by several business modules."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

EmployeeId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class AuditOut(BaseModel):
    """Audit fields returned with every record."""

    created_by: str | None
    created_at: datetime
    modified_by: str | None
    modified_at: datetime | None
