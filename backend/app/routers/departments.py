from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/departments", tags=["Departments"])

# Sirf super admin department add/edit/delete kar sakta hai
admin_only = require_roles(models.Role.super_admin)


@router.get("", response_model=list[schemas.DepartmentOut])
def list_departments(db: Session = Depends(get_db)):
    """Public: sabko dikhta hai (register form ka dropdown, admission page, etc.)"""
    return db.scalars(select(models.Department).order_by(models.Department.name)).all()


@router.get("/{dept_id}", response_model=schemas.DepartmentOut)
def get_department(dept_id: int, db: Session = Depends(get_db)):
    dept = db.get(models.Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    return dept


@router.post("", response_model=schemas.DepartmentOut,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(admin_only)])
def create_department(data: schemas.DepartmentCreate, db: Session = Depends(get_db)):
    code = data.code.upper().strip()
    if db.scalar(select(models.Department).where(
            (models.Department.code == code) | (models.Department.name == data.name))):
        raise HTTPException(status_code=400, detail="Department name or code already exists")

    dept = models.Department(name=data.name.strip(), code=code, about=data.about)
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


@router.put("/{dept_id}", response_model=schemas.DepartmentOut,
            dependencies=[Depends(admin_only)])
def update_department(dept_id: int, data: schemas.DepartmentUpdate,
                      db: Session = Depends(get_db)):
    dept = db.get(models.Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    changes = data.model_dump(exclude_unset=True)
    if "code" in changes and changes["code"]:
        changes["code"] = changes["code"].upper().strip()
        clash = db.scalar(select(models.Department).where(
            models.Department.code == changes["code"], models.Department.id != dept_id))
        if clash:
            raise HTTPException(status_code=400, detail="Department code already exists")

    for field, value in changes.items():
        setattr(dept, field, value)
    db.commit()
    db.refresh(dept)
    return dept


@router.delete("/{dept_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_department(dept_id: int, db: Session = Depends(get_db)):
    dept = db.get(models.Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    # Agar students ya faculty is department se jude hain to delete mat karne do
    in_use = (db.scalar(select(models.User.id).where(models.User.department_id == dept_id).limit(1))
              or db.scalar(select(models.Faculty.id).where(models.Faculty.department_id == dept_id).limit(1)))
    if in_use:
        raise HTTPException(status_code=400,
                            detail="Department is in use by students or faculty, so it cannot be deleted")

    db.delete(dept)
    db.commit()