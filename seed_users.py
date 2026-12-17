from backend.app.db.session import SessionLocal
from backend.app.models.user import User
from backend.app.models.role import Role
from backend.app.core.security import hash_password


def ensure_role(db, role_name, description=""):
    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(name=role_name, description=description)
        db.add(role)
        db.commit()
        db.refresh(role)
        print(f"➕ Created missing role: {role_name}")
    return role


def create_user(db, username, email, password, full_name, role_name):
    existing = db.query(User).filter(User.username == username).first()
    if existing:
        print(f"⚠️  User '{username}' already exists. Skipping.")
        return

    role = ensure_role(db, role_name)

    new_user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        role_id=role.id,
        is_active=True
    )
    db.add(new_user)
    db.commit()
    print(f"✅ Created {role_name}: {username} (Password: {password})")


if __name__ == "__main__":
    db = SessionLocal()
    print("Ensuring roles & creating users...\n")

    # Ensure all 5 roles exist
    ensure_role(db, "Admin", "System Administrator with full access")
    ensure_role(db, "Doctor", "Hospital Physician")
    ensure_role(db, "Pharmacist", "Clinical Pharmacist")
    ensure_role(db, "Nurse", "Hospital Nursing Staff")
    ensure_role(db, "Pharm-D Student", "Doctor of Pharmacy Student")

    # 0. Admin User
    create_user(
        db,
        username="admin",
        email="admin@hospital.com",
        password="AdminPass123",
        full_name="System Administrator",
        role_name="Admin"
    )

    # 1. Doctor User
    create_user(
        db,
        username="dr_ahmed",
        email="dr.ahmed@hospital.com",
        password="DoctorPass123",
        full_name="Dr. Ahmed Khan",
        role_name="Doctor"
    )

    # 2. Nurse User
    create_user(
        db,
        username="nurse_fatima",
        email="nurse.fatima@hospital.com",
        password="NursePass123",
        full_name="Nurse Fatima Bibi",
        role_name="Nurse"
    )

    # 3. Pharmacist User
    create_user(
        db,
        username="pharm_ali",
        email="pharm.ali@hospital.com",
        password="PharmPass123",
        full_name="Pharmacist Ali Raza",
        role_name="Pharmacist"
    )

    db.close()
    print("\n🎉 Done! Admin login -> username: admin | password: AdminPass123")