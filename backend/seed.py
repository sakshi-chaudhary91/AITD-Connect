"""
Ek baar chalao:  python -m backend.seed
Departments aur super admin account banata hai. Dobara chalane se duplicate nahi banta.
"""
import getpass
from sqlalchemy import select

from .app.database import SessionLocal, Base, engine
from .app import models
from .app.auth import hash_password

# DHYAN: ye list apne college ke hisaab se edit karo (official website se check karke).
DEPARTMENTS = [
    ("Computer Science & Engineering", "CSE"),
    ("Computer Science & Engineering (AI & ML)", "CSE-AIML"),
    ("Information Technology", "IT"),
    ("Electronics & Communication Engineering", "ECE"),
    ("Electrical Engineering", "EE"),
    ("Mechanical Engineering", "ME"),
    ("Civil Engineering", "CE"),
]


def seed_departments(db):
    added = 0
    for name, code in DEPARTMENTS:
        exists = db.scalar(select(models.Department).where(models.Department.code == code))
        if not exists:
            db.add(models.Department(name=name, code=code))
            added += 1
    db.commit()
    print(f"Departments added: {added} (total {len(DEPARTMENTS)} in list)")


def seed_admin(db):
    existing = db.scalar(
        select(models.User).where(models.User.role == models.Role.super_admin))
    if existing:
        print(f"Super admin already exists: {existing.email}")
        return

    print("\nSuper admin account banate hain.")
    name = input("Name: ").strip() or "Admin"
    email = input("Email: ").strip().lower()
    password = input("Password (min 6 chars, ab typing dikhegi): ").strip()

    if not email or len(password) < 6:
        print("Email khaali hai ya password chhota hai. Dobara chalao.")
        return

    db.add(models.User(
        name=name, email=email,
        password_hash=hash_password(password),
        role=models.Role.super_admin,
    ))
    db.commit()
    print(f"Super admin created: {email}")


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_departments(db)
        seed_admin(db)