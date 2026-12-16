from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/hostels", tags=["Hostels"])

admin_only = require_roles(models.Role.super_admin)
H = models.HostelInfo


def get_or_404(db: Session, hostel_id: int) -> models.HostelInfo:
    hostel = db.get(H, hostel_id)
    if not hostel:
        raise HTTPException(status_code=404, detail="Hostel not found")
    return hostel


def check_unique(db: Session, name: str, gender: str, exclude_id: int | None = None):
    stmt = select(H.id).where(H.name.ilike(name.strip()), H.gender == gender)
    if exclude_id is not None:
        stmt = stmt.where(H.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(status_code=400, detail="A hostel with this name already exists")


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.HostelOut])
def list_hostels(gender: schemas.HostelGender | None = None,
                 db: Session = Depends(get_db)):
    stmt = select(H)
    if gender:
        stmt = stmt.where(H.gender == gender)
    return db.scalars(stmt.order_by(H.gender, H.name)).all()


@router.get("/{hostel_id}", response_model=schemas.HostelOut)
def get_hostel(hostel_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, hostel_id)


# ---------- Write (super admin) ----------
@router.post("", response_model=schemas.HostelOut,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(admin_only)])
def create_hostel(data: schemas.HostelCreate, db: Session = Depends(get_db)):
    check_unique(db, data.name, data.gender)
    hostel = H(**data.model_dump())
    db.add(hostel)
    db.commit()
    db.refresh(hostel)
    return hostel


@router.put("/{hostel_id}", response_model=schemas.HostelOut,
            dependencies=[Depends(admin_only)])
def update_hostel(hostel_id: int, data: schemas.HostelUpdate, db: Session = Depends(get_db)):
    hostel = get_or_404(db, hostel_id)
    changes = data.model_dump(exclude_unset=True)

    for required in ("name", "gender"):
        if required in changes and changes[required] is None:
            raise HTTPException(status_code=400, detail=f"{required} cannot be empty")

    check_unique(db, changes.get("name", hostel.name),
                 changes.get("gender", hostel.gender), exclude_id=hostel_id)

    for field, value in changes.items():
        setattr(hostel, field, value)
    db.commit()
    db.refresh(hostel)
    return hostel


@router.delete("/{hostel_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_hostel(hostel_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, hostel_id))
    db.commit()