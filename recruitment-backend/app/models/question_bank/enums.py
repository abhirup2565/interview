from enum import StrEnum


class SelectionCriteriaType(StrEnum):
    """How a selection criterion is answered and scored."""

    WEIGHTED = "WEIGHTED"  # scored, with a weightage; a job's weightages add up to 100
    RANGE = "RANGE"  # the answer must fall between an expected min and max
    YES_NO = "YES_NO"  # the answer must match an expected yes or no
