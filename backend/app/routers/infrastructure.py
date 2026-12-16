from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/infrastructure", tags=["Infrastructure"])

admin_only = require_roles(models.Role.super_admin)
I = models.Infrastructure


def get_or_404(db: Session, item_id: int) -> models.Infrastructure:
    item = db.get(I, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Facility not found")
    return item


def check_unique(db: Session, name: str, exclude_id: int | None = None):
    stmt = select(I.id).where(I.name.ilike(name.strip()))
    if exclude_id is not None:
        stmt = stmt.where(I.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(status_code=400, detail="A facility with this name already exists")


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.InfrastructureOut])
def list_facilities(q: str | None = Query(default=None, description="Naam ya description me search"),
                    db: Session = Depends(get_db)):
    stmt = select(I)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(I.name.ilike(like), I.description.ilike(like)))
    return db.scalars(stmt.order_by(I.name)).all()


@router.get("/{item_id}", response_model=schemas.InfrastructureOut)
def get_facility(item_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, item_id)


# ---------- Write (super admin) ----------
@router.post("", response_model=schemas.InfrastructureOut,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(admin_only)])
def create_facility(data: schemas.InfrastructureCreate, db: Session = Depends(get_db)):
    check_unique(db, data.name)
    item = I(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{item_id}", response_model=schemas.InfrastructureOut,
            dependencies=[Depends(admin_only)])
def update_facility(item_id: int, data: schemas.InfrastructureUpdate,
                    db: Session = Depends(get_db)):
    item = get_or_404(db, item_id)
    changes = data.model_dump(exclude_unset=True)

    if "name" in changes:
        if changes["name"] is None:
            raise HTTPException(status_code=400, detail="name cannot be empty")
        check_unique(db, changes["name"], exclude_id=item_id)

    for field, value in changes.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_facility(item_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, item_id))
    db.commit()