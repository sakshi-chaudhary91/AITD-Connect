from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import (hash_password, verify_password,
                    create_access_token, get_current_user)
from ..database import get_db

router = APIRouter(prefix="/auth", tags=["Auth"])


def _token_response(user: models.User) -> dict:
    return {
        "access_token": create_access_token(user.id, user.role.value),
        "token_type": "bearer",
        "user": schemas.UserOut.model_validate(user),
    }


@router.post("/register", response_model=schemas.Token, status_code=status.HTTP_201_CREATED)
def register(data: schemas.UserRegister, db: Session = Depends(get_db)):
    """Public registration sirf student account banata hai."""
    email = data.email.lower()

    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(status_code=400, detail="Email already registered")

    if data.department_id and not db.get(models.Department, data.department_id):
        raise HTTPException(status_code=400, detail="Invalid department")

    user = models.User(
        name=data.name,
        email=email,
        password_hash=hash_password(data.password),
        role=models.Role.student,  # admin/faculty seed script se banenge
        department_id=data.department_id,
        semester=data.semester,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.post("/login", response_model=schemas.Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Swagger ke Authorize button ke liye 'username' field me email daalna hai."""
    user = db.scalar(select(models.User).where(models.User.email == form.username.lower()))

    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _token_response(user)


@router.get("/me", response_model=schemas.UserOut)
def me(current_user: models.User = Depends(get_current_user)):
    """Logged-in user ki profile."""
    return current_user

@router.put("/me", response_model=schemas.UserOut)
def update_me(data: schemas.ProfileUpdate,
              current_user: models.User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Student apna naam, department ya semester badal sakta hai. Role nahi badal sakta."""
    changes = data.model_dump(exclude_unset=True)

    if current_user.role != models.Role.student and (
            "department_id" in changes or "semester" in changes):
        raise HTTPException(
            status_code=403,
            detail="Department and semester of staff accounts can be changed only by an admin")
    if "name" in changes and changes["name"] is None:
        raise HTTPException(status_code=400, detail="name cannot be empty")
    if changes.get("department_id") is not None and not db.get(
            models.Department, changes["department_id"]):
        raise HTTPException(status_code=400, detail="Invalid department")

    for field, value in changes.items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password", response_model=schemas.Message)
def change_password(data: schemas.ChangePassword,
                    current_user: models.User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(data.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(status_code=400,
                            detail="New password must be different from the current one")
    current_user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"detail": "Password changed successfully"}