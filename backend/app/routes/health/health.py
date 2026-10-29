from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.router import StandardAPIRouter

router = StandardAPIRouter(prefix="/health", tags=["Health"])


@router.get("", message="Service is healthy")
def health_check(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"api": "up", "database": "up"}
