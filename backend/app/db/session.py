import os
from pathlib import Path
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# Load environment variables from project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

# Read database configuration
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

# Option 1: Support full DATABASE_URL (handy for Neon / cloud hosting)
raw_database_url = os.getenv("DATABASE_URL", "").strip()

if raw_database_url:
    if raw_database_url.startswith("postgres://"):
        database_url = raw_database_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif raw_database_url.startswith("postgresql://"):
        database_url = raw_database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    else:
        database_url = raw_database_url
else:
    # Option 2: Build URL from individual DB variables
    required_values = [DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD]

    if not all(required_values):
        raise RuntimeError("Database configuration is incomplete.")

    # Auto-enable SSL for cloud databases (like Neon); local DB stays normal
    ssl_mode = os.getenv("DB_SSLMODE")
    query = {}
    if ssl_mode:
        query["sslmode"] = ssl_mode
    elif DB_HOST.strip().lower() not in ("localhost", "127.0.0.1"):
        query["sslmode"] = "require"

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=int(DB_PORT),
        database=DB_NAME,
        query=query,
    )

# Create database engine
engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_recycle=300,
)

# Database Session
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Database Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Test database connection
def test_connection():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        print("SUCCESS: PostgreSQL database connected!")
        return True
    except Exception as error:
        print("Database connection failed.")
        print("Error type:", type(error).__name__)
        return False