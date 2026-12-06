from fastapi import FastAPI, Depends
from backend.app.api.auth import router as auth_router
from backend.app.api.dependencies import require_role
from backend.app.api.medicine import router as medicine_router
from backend.app.api.prescription import router as prescription_router
from backend.app.api.chat import router as chat_router
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Healthcare AI Chatbot API",
    description="Medicine Information and Drug Safety System",
    version="1.0.0"
)

# Enable CORS for Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"], # Live Server ka exact address
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Register Authentication API
app.include_router(auth_router)
app.include_router(medicine_router)
app.include_router(prescription_router)
app.include_router(chat_router)

# Role-Based Access Control Test APIs

@app.get("/test/admin")
def admin_test(current_user=Depends(require_role("Admin"))):
    return {
        "message": "Admin access granted",
        "role": current_user.role.name
    }


@app.get("/test/doctor")
def doctor_test(current_user=Depends(require_role("Doctor"))):
    return {
        "message": "Doctor access granted",
        "role": current_user.role.name
    }


@app.get("/test/pharmacist")
def pharmacist_test(current_user=Depends(require_role("Pharmacist"))):
    return {
        "message": "Pharmacist access granted",
        "role": current_user.role.name
    }


@app.get("/test/student")
def student_test(current_user=Depends(require_role("Pharm-D Student"))):
    return {
        "message": "Pharm-D Student access granted",
        "role": current_user.role.name
    }

@app.get("/")
def home():
    return {
        "message": "Healthcare AI Chatbot API is running!",
        "status": "success"
    }