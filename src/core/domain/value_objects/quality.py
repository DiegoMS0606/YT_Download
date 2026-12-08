# core/domain/value_objects/quality.py

from enum import Enum

class Quality(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    ORIGINAL= "original"