from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import DATABASE_URL

# SQLite ke liye ye option zaroori hai (FastAPI multiple threads use karta hai)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Har API request ko ek database session dega, kaam ke baad band kar dega."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()