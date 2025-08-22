from bson import ObjectId
from typing import Any


def to_serializable(obj: Any) -> Any:
    """Recursively convert bson.ObjectId to str for JSON-safe responses."""
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, list):
        return [to_serializable(item) for item in obj]
    if isinstance(obj, dict):
        return {k: to_serializable(v) for k, v in obj.items()}
    return obj
