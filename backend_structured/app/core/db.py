# Wrapper around existing database module to fit new structure
from app.database import connect_to_mongo, close_mongo_connection, get_database, db  # type: ignore

__all__ = [
    "connect_to_mongo",
    "close_mongo_connection",
    "get_database",
    "db",
]
