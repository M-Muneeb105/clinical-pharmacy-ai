from pathlib import Path
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.app.db.session import engine
from backend.app.db.base import Base
import backend.app.models.workflow      # noqa: F401 - register workflow tables
import backend.app.models.patient_file  # noqa: F401 - register patient file tables

from backend.app.api.auth import router as auth_router
from backend.app.api.admin import router as admin_router
from backend.app.api.dependencies import require_role
from backend.app.api.medicine import router as medicine_router
from backend.app.api.prescription import router as prescription_router
from backend.app.api.chat import router as chat_router
from backend.app.api.workflow import router as workflow_router
from backend.app.api.patient_files import router as patient_files_router

# Automatically create missing database tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Healthcare AI Chatbot API",
    description="Medicine Information and Drug Safety System",
    version="1.0.0"
)

# Enable CORS for Frontend (Dev Tunnels, Vercel & Localhost)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register APIs
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(medicine_router)
app.include_router(prescription_router)
app.include_router(chat_router)
app.include_router(workflow_router)
app.include_router(patient_files_router)

# Locate frontend/index.html
BASE_DIR = Path(__file__).resolve().parents[2]
FRONTEND_INDEX = BASE_DIR / "frontend" / "index.html"

# Role-Based Access Control Test APIs
@app.get("/test/admin")
def admin_test(current_user=Depends(require_role("Admin"))):
    return {"message": "Admin access granted", "role": current_user.role.name}

@app.get("/test/doctor")
def doctor_test(current_user=Depends(require_role("Doctor"))):
    return {"message": "Doctor access granted", "role": current_user.role.name}

@app.get("/test/pharmacist")
def pharmacist_test(current_user=Depends(require_role("Pharmacist"))):
    return {"message": "Pharmacist access granted", "role": current_user.role.name}

@app.get("/test/student")
def student_test(current_user=Depends(require_role("Pharm-D Student"))):
    return {"message": "Pharm-D Student access granted", "role": current_user.role.name}

@app.get("/api/health")
def health_check():
    return {"message": "Healthcare AI Chatbot API is running!", "status": "success"}

@app.get("/")
def serve_frontend():
    if FRONTEND_INDEX.exists():
        return FileResponse(
            FRONTEND_INDEX,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return {"message": "Frontend index.html not found", "path": str(FRONTEND_INDEX)}