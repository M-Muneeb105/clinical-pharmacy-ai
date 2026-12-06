from backend.app.db.base import Base
from backend.app.db.session import engine
import backend.app.models

def create_tables():
    Base.metadata.create_all(bind=engine)
    print("SUCCESS: All database tables created!")

if __name__ == "__main__":
    create_tables()