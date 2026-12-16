from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import hash_password, require_roles
from ..database import get_db

admin_only = require_roles(models.Role.super_admin)

# Is router ka har endpoint sirf super admin ke liye hai
router = APIRouter(prefix="/admin/users", tags=["Admin: Users"],
                   dependencies=[Depends(admin_only)])

U = models.User
STAFF_NEEDING_DEPT = (models.Role.faculty, models.Role.dept_admin)


def get_user_or_404(db: Session, user_id: int) -> models.User:
    user = db.get(U, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def check_department(db: Session, department_id: int | None):
    if department_id is not None and not db.get(models.Department, department_id):
        raise HTTPException(status_code=400, detail="Invalid department")


# ---------- List ----------
@router.get("", response_model=list[schemas.UserOut])
def list_users(
    role: models.Role | None = None,
    department_id: int | None = None,
    q: str | None = Query(default=None, description="Naam ya email me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(U)
    if role:
        stmt = stmt.where(U.role == role)
    if department_id is not None:
        stmt = stmt.where(U.department_id == department_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(U.name.ilike(like), U.email.ilike(like)))
    return db.scalars(stmt.order_by(U.created_at.desc()).offset(skip).limit(limit)).all()


@router.get("/{user_id}", response_model=schemas.UserOut)
def get_user(user_id: int, db: Session = Depends(get_db)):
    return get_user_or_404(db, user_id)


# ---------- Create ----------
@router.post("", response_model=schemas.UserOut, status_code=status.HTTP_201_CREATED)
def create_user(data: schemas.AdminUserCreate, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(U.id).where(U.email == email)):
        raise HTTPException(status_code=400, detail="Email already registered")
    check_department(db, data.department_id)

    user = U(
        name=data.name.strip(), email=email,
        password_hash=hash_password(data.password),
        role=data.role, department_id=data.department_id, semester=data.semester,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ---------- Update ----------
@router.put("/{user_id}", response_model=schemas.UserOut)
def update_user(user_id: int, data: schemas.AdminUserUpdate,
                admin: models.User = Depends(admin_only),
                db: Session = Depends(get_db)):
    user = get_user_or_404(db, user_id)
    changes = data.model_dump(exclude_unset=True)

    if "role" in changes and changes["role"] is None:
        raise HTTPException(status_code=400, detail="role cannot be empty")
    if "name" in changes and changes["name"] is None:
        raise HTTPException(status_code=400, detail="name cannot be empty")
    if user.id == admin.id and "role" in changes and changes["role"] != user.role:
        raise HTTPException(status_code=400, detail="You cannot change your own role")

    check_department(db, changes.get("department_id"))

    role = changes.get("role", user.role)
    department_id = changes.get("department_id", user.department_id)

    if role in STAFF_NEEDING_DEPT and department_id is None:
        raise HTTPException(status_code=400,
                            detail="Faculty and dept_admin must have a department")
    if role != models.Role.student:
        if changes.get("semester") is not None:
            raise HTTPException(status_code=400, detail="Semester is only for students")
        changes["semester"] = None  # staff ka semester nahi hota

    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


# ---------- Reset password ----------
@router.post("/{user_id}/reset-password", response_model=schemas.Message)
def reset_password(user_id: int, data: schemas.PasswordReset, db: Session = Depends(get_db)):
    user = get_user_or_404(db, user_id)
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"detail": f"Password updated for {user.email}"}


# ---------- Delete ----------
@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int,
                admin: models.User = Depends(admin_only),
                db: Session = Depends(get_db)):
    user = get_user_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    # Notices aur chat logs delete nahi hote, bas user se link hat jata hai
    db.execute(update(models.Notice).where(models.Notice.posted_by == user_id)
               .values(posted_by=None))
    db.execute(update(models.ChatLog).where(models.ChatLog.user_id == user_id)
               .values(user_id=None))
    db.delete(user)
    db.commit()