import uuid
from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query,
                     UploadFile, status)
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user, require_roles
from ..config import UPLOAD_DIR
from ..database import get_db

router = APIRouter(prefix="/notices", tags=["Notices"])

poster_roles = require_roles(models.Role.super_admin,
                             models.Role.dept_admin,
                             models.Role.faculty)
MAX_PDF_MB = 10


# ---------- Helpers ----------
def save_pdf(file: UploadFile) -> str:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")
    content = file.file.read()
    if len(content) > MAX_PDF_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File too large (max {MAX_PDF_MB} MB)")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF")
    name = f"{uuid.uuid4().hex}.pdf"
    (UPLOAD_DIR / name).write_bytes(content)
    return name


def delete_file(name: str | None):
    if name:
        path = UPLOAD_DIR / name
        if path.exists():
            path.unlink()


def check_department_permission(user: models.User, department_id: int | None):
    """Super admin kahin bhi post kar sakta hai; baaki sirf apni department me."""
    if user.role == models.Role.super_admin:
        return
    if department_id is None or department_id != user.department_id:
        raise HTTPException(status_code=403,
                            detail="You can post notices only for your own department")


def apply_audience(stmt, department_id: int | None, semester: int | None):
    """Department/semester filter me 'sabke liye' wale notices (NULL) bhi shamil hote hain."""
    if department_id is not None:
        stmt = stmt.where(or_(models.Notice.department_id == department_id,
                              models.Notice.department_id.is_(None)))
    if semester is not None:
        stmt = stmt.where(or_(models.Notice.semester == semester,
                              models.Notice.semester.is_(None)))
    return stmt


def get_notice_or_404(db: Session, notice_id: int) -> models.Notice:
    notice = db.get(models.Notice, notice_id)
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    return notice


def check_can_modify(user: models.User, notice: models.Notice):
    if user.role != models.Role.super_admin and notice.posted_by != user.id:
        raise HTTPException(status_code=403, detail="You can modify only your own notices")


# ---------- Read ----------
@router.get("", response_model=list[schemas.NoticeOut])
def list_notices(
    category: models.NoticeCategory | None = None,
    department_id: int | None = None,
    semester: int | None = Query(default=None, ge=1, le=8),
    q: str | None = Query(default=None, description="Title ya description me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(models.Notice)
    if category:
        stmt = stmt.where(models.Notice.category == category)
    stmt = apply_audience(stmt, department_id, semester)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(models.Notice.title.ilike(like),
                              models.Notice.description.ilike(like)))
    stmt = stmt.order_by(models.Notice.posted_on.desc()).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/mine", response_model=list[schemas.NoticeOut])
def my_notices(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Logged-in student ki apni branch aur semester ke notices."""
    stmt = apply_audience(select(models.Notice), user.department_id, user.semester)
    stmt = stmt.order_by(models.Notice.posted_on.desc()).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/{notice_id}", response_model=schemas.NoticeOut)
def get_notice(notice_id: int, db: Session = Depends(get_db)):
    notice = get_notice_or_404(db, notice_id)
    notice.views += 1
    db.commit()
    db.refresh(notice)
    return notice


# ---------- Write ----------
@router.post("", response_model=schemas.NoticeOut, status_code=status.HTTP_201_CREATED)
def create_notice(
    title: str = Form(..., min_length=3, max_length=200),
    description: str | None = Form(None),
    category: models.NoticeCategory = Form(models.NoticeCategory.general),
    department_id: int | None = Form(None),
    semester: int | None = Form(None, ge=1, le=8),
    file: UploadFile | None = File(None),
    user: models.User = Depends(poster_roles),
    db: Session = Depends(get_db),
):
    check_department_permission(user, department_id)
    if department_id is not None and not db.get(models.Department, department_id):
        raise HTTPException(status_code=400, detail="Invalid department")

    saved_name = save_pdf(file) if file and file.filename else None

    notice = models.Notice(
        title=title.strip(), description=description, category=category,
        department_id=department_id, semester=semester,
        file_path=saved_name, posted_by=user.id,
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return notice


@router.put("/{notice_id}", response_model=schemas.NoticeOut)
def update_notice(notice_id: int, data: schemas.NoticeUpdate,
                  user: models.User = Depends(poster_roles),
                  db: Session = Depends(get_db)):
    notice = get_notice_or_404(db, notice_id)
    check_can_modify(user, notice)

    changes = data.model_dump(exclude_unset=True)
    if "department_id" in changes:
        check_department_permission(user, changes["department_id"])
    for field, value in changes.items():
        setattr(notice, field, value)
    db.commit()
    db.refresh(notice)
    return notice


@router.delete("/{notice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notice(notice_id: int, user: models.User = Depends(poster_roles),
                  db: Session = Depends(get_db)):
    notice = get_notice_or_404(db, notice_id)
    check_can_modify(user, notice)
    delete_file(notice.file_path)
    db.delete(notice)
    db.commit()