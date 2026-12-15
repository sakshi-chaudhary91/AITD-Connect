from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/events", tags=["Events"])

manager = require_roles(models.Role.super_admin, models.Role.dept_admin)


def get_event_or_404(db: Session, event_id: int) -> models.Event:
    event = db.get(models.Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.EventOut])
def list_events(
    upcoming: bool = Query(default=False, description="True = sirf aane wale ya chal rahe events"),
    from_date: date | None = Query(default=None, description="Is date ke baad/ke dauran ke events"),
    to_date: date | None = Query(default=None, description="Is date se pehle shuru hone wale events"),
    organizer: str | None = None,
    q: str | None = Query(default=None, description="Title, venue ya description me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    # end_date khaali ho to event ek din ka maana jata hai
    last_day = func.coalesce(models.Event.end_date, models.Event.start_date)

    stmt = select(models.Event)
    if upcoming:
        stmt = stmt.where(last_day >= date.today())
    if from_date:
        stmt = stmt.where(last_day >= from_date)
    if to_date:
        stmt = stmt.where(models.Event.start_date <= to_date)
    if organizer:
        stmt = stmt.where(models.Event.organizer.ilike(f"%{organizer.strip()}%"))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(models.Event.title.ilike(like),
                              models.Event.venue.ilike(like),
                              models.Event.description.ilike(like)))

    # Upcoming me sabse nazdeek wala pehle, warna naya pehle
    order = models.Event.start_date.asc() if upcoming else models.Event.start_date.desc()
    return db.scalars(stmt.order_by(order).offset(skip).limit(limit)).all()


@router.get("/{event_id}", response_model=schemas.EventOut)
def get_event(event_id: int, db: Session = Depends(get_db)):
    return get_event_or_404(db, event_id)


# ---------- Write (admin) ----------
@router.post("", response_model=schemas.EventOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(manager)])
def create_event(data: schemas.EventCreate, db: Session = Depends(get_db)):
    event = models.Event(**data.model_dump())
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


@router.put("/{event_id}", response_model=schemas.EventOut, dependencies=[Depends(manager)])
def update_event(event_id: int, data: schemas.EventUpdate, db: Session = Depends(get_db)):
    event = get_event_or_404(db, event_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(event, field, value)

    if event.end_date and event.end_date < event.start_date:
        db.rollback()
        raise HTTPException(status_code=400, detail="end_date cannot be before start_date")

    db.commit()
    db.refresh(event)
    return event


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(manager)])
def delete_event(event_id: int, db: Session = Depends(get_db)):
    db.delete(get_event_or_404(db, event_id))
    db.commit()