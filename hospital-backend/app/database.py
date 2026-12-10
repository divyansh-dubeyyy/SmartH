import os
import shutil
import tempfile
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

def _get_writable_sqlite_url() -> str:
    """Use /tmp/hospital.db on Vercel (where /var/task is read-only), seeding from bundled hospital.db if present."""
    is_vercel = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
    backend_root = Path(__file__).resolve().parent.parent
    bundled_db = backend_root / "hospital.db"

    if is_vercel or not os.access(backend_root, os.W_OK):
        tmp_db = Path(tempfile.gettempdir()) / "hospital.db"
        if not tmp_db.exists() and bundled_db.exists():
            try:
                shutil.copy2(bundled_db, tmp_db)
            except Exception as copy_err:
                print(f"Warning: could not copy bundled DB to /tmp: {copy_err}")
        return f"sqlite:///{tmp_db.as_posix()}"

    return "sqlite:///./hospital.db"

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")

# Fallback to SQLite if DATABASE_URL is not set (or redirect relative SQLite to /tmp on Vercel)
if not SQLALCHEMY_DATABASE_URL or (
    SQLALCHEMY_DATABASE_URL.startswith("sqlite:///./")
    and (os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
):
    SQLALCHEMY_DATABASE_URL = _get_writable_sqlite_url()

# Check if SQLite is used
is_sqlite = SQLALCHEMY_DATABASE_URL.startswith("sqlite")

# Add check_same_thread for SQLite
connect_args = {"check_same_thread": False} if is_sqlite else {}

try:
    if not is_sqlite and "mysql" in SQLALCHEMY_DATABASE_URL:
        # Try to auto-create MySQL database if it doesn't exist
        try:
            base_url, db_name = SQLALCHEMY_DATABASE_URL.rsplit("/", 1)
            if "?" in db_name:
                db_name = db_name.split("?", 1)[0]
            temp_engine = create_engine(base_url)
            from sqlalchemy import text
            with temp_engine.connect() as conn:
                conn.execute(text(f"CREATE DATABASE IF NOT EXISTS {db_name}"))
            temp_engine.dispose()
            print(f"MySQL Database '{db_name}' ensured to exist.")
        except Exception as e:
            print(f"MySQL database auto-creation failed: {e}. Attempting standard connection...")
            
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args=connect_args)
    # Test connection
    with engine.connect() as conn:
        pass
except Exception as e:
    print(f"Failed to connect to database using {SQLALCHEMY_DATABASE_URL}: {e}")
    fallback_url = _get_writable_sqlite_url()
    print(f"Falling back to SQLite ({fallback_url})...")
    SQLALCHEMY_DATABASE_URL = fallback_url
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
