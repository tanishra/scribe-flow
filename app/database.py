from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from .settings import get_settings

settings = get_settings()
DATABASE_URL = settings.database_url

# SQLite needs check_same_thread=False for multi-threading.
# PostgreSQL benefits from pool_pre_ping to recover from dropped connections.
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args=connect_args,
    pool_pre_ping=True if "postgresql" in DATABASE_URL else False,
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if "sqlite" in DATABASE_URL:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


def create_db_and_tables():
    """Create tables for local development.

    Production schema changes go through Alembic. This helper remains for
    tests and the first-run local experience until the migration cutover.
    """
    SQLModel.metadata.create_all(engine)


def get_session():
    """FastAPI dependency that provides a database session."""
    with Session(engine) as session:
        yield session
