from datetime import date, datetime, time, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/enquiries", tags=["Enquiries"])

admin_only = require_roles(models.Role.super_admin)
E = models.Enquiry


# ---------- Public: admission enquiry form ----------
@router.post("", response_model=schemas.EnquiryReceipt, status_code=status.HTTP_201_CREATED)
def submit_enquiry(data: schemas.EnquiryCreate, db: Session = Depends(get_db)):
    """Bina login ke koi bhi enquiry bhej sakta hai."""
    since = datetime.utcnow() - timedelta(hours=24)
    recent = db.scalar(select(E.id).where(E.phone == data.phone, E.created_at >= since).limit(1))
    if recent:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="We have already received an enquiry from this number recently. Our team will contact you soon.")

    enquiry = E(**data.model_dump(), source="form")
    db.add(enquiry)
    db.commit()
    db.refresh(enquiry)
    return schemas.EnquiryReceipt(
        id=enquiry.id,
        message="Thank you! Your enquiry has been received and our admission team will contact you soon.")


# ---------- Admin: leads dekhna ----------
@router.get("", response_model=list[schemas.EnquiryOut], dependencies=[Depends(admin_only)])
def list_enquiries(
    source: str | None = Query(default=None, pattern="^(form|chatbot)$"),
    course_interest: str | None = None,
    q: str | None = Query(default=None, description="Naam, phone ya email me search"),
    from_date: date | None = None,
    to_date: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(E)
    if source:
        stmt = stmt.where(E.source == source)
    if course_interest:
        stmt = stmt.where(E.course_interest.ilike(f"%{course_interest.strip()}%"))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(E.name.ilike(like), E.phone.ilike(like), E.email.ilike(like)))
    if from_date:
        stmt = stmt.where(E.created_at >= datetime.combine(from_date, time.min))
    if to_date:  # to_date wala poora din shamil
        stmt = stmt.where(E.created_at < datetime.combine(to_date + timedelta(days=1), time.min))
    return db.scalars(stmt.order_by(E.created_at.desc()).offset(skip).limit(limit)).all()


@router.get("/{enquiry_id}", response_model=schemas.EnquiryOut,
            dependencies=[Depends(admin_only)])
def get_enquiry(enquiry_id: int, db: Session = Depends(get_db)):
    enquiry = db.get(E, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enquiry


@router.delete("/{enquiry_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_enquiry(enquiry_id: int, db: Session = Depends(get_db)):
    enquiry = db.get(E, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    db.delete(enquiry)
    db.commit()