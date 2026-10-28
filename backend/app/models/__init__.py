# Import every model here so Base.metadata knows about all tables.
from app.models.candidate import Candidate

__all__ = ["Candidate"]
