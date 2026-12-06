import os
from pathlib import Path
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Load environment variables from project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

# Read the single DATABASE_URL from .env
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from .env file.")

# Ensure the correct driver (psycopg) is used for PostgreSQL
# Neon provides 'postgresql://', but your project uses 'psycopg' (v3)
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# Create database engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True # Yeh check karta hai ke connection zinda hai ya nahi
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
        print("SUCCESS: Neon PostgreSQL database connected!")
        return True

    except Exception as error:
        print("Database connection failed.")
        print("Error type:", type(error).__name__)
        print("Error details:", str(error))
        return False