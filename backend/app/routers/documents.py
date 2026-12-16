from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query,
                     UploadFile, status)
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..chatbot.ingest import delete_chunks, ingest_document
from ..database import get_db
from .notices import delete_file, save_pdf  # reuse the PDF validation and storage

# Every endpoint in this router is for the super admin only.
router = APIRouter(
    prefix="/admin/documents",
    tags=["Admin: Chatbot Documents"],
    dependencies=[Depends(require_roles(models.Role.super_admin))],
)

D = models.Document


def get_or_404(db: Session, document_id: int) -> models.Document:
    document = db.get(D, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def build_upload_response(document: models.Document, stats: dict) -> schemas.DocumentUploadOut:
    warning = None
    if stats["chunks"] == 0:
        warning = ("No text could be extracted. This looks like a scanned PDF "
                   "and needs OCR before the chatbot can use it.")
    elif stats["empty_pages"] > 0:
        warning = (f"{stats['empty_pages']} page(s) had no extractable text "
                   "and were skipped (scanned pages need OCR).")

    base = schemas.DocumentOut.model_validate(document).model_dump(exclude={"file_url"})
    return schemas.DocumentUploadOut(
        **base, pages=stats["pages"], empty_pages=stats["empty_pages"], warning=warning)


@router.post("", response_model=schemas.DocumentUploadOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    title: str = Form(..., min_length=3, max_length=200),
    doc_type: schemas.DocType = Form("other"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload a PDF. Its text is extracted and split into searchable chunks."""
    saved_name = save_pdf(file)
    document = D(title=title.strip(), doc_type=doc_type, file_path=saved_name)
    db.add(document)
    db.commit()
    db.refresh(document)

    try:
        stats = ingest_document(db, document)
    except Exception:
        # Do not keep a document that cannot be read.
        db.rollback()
        delete_chunks(db, document.id)
        db.delete(document)
        db.commit()
        delete_file(saved_name)
        raise HTTPException(status_code=422, detail="Could not read text from this PDF")

    db.refresh(document)
    return build_upload_response(document, stats)


@router.get("", response_model=list[schemas.DocumentOut])
def list_documents(
    doc_type: schemas.DocType | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(D)
    if doc_type:
        stmt = stmt.where(D.doc_type == doc_type)
    return db.scalars(stmt.order_by(D.uploaded_on.desc()).offset(skip).limit(limit)).all()


@router.get("/{document_id}", response_model=schemas.DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, document_id)


@router.get("/{document_id}/chunks", response_model=list[schemas.ChunkOut])
def list_chunks(
    document_id: int,
    page: int | None = Query(default=None, ge=1, description="Show only this page"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Preview the extracted text to check that extraction worked well."""
    get_or_404(db, document_id)
    stmt = select(models.DocumentChunk).where(models.DocumentChunk.document_id == document_id)
    if page is not None:
        stmt = stmt.where(models.DocumentChunk.page_number == page)
    stmt = stmt.order_by(models.DocumentChunk.chunk_index).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.post("/{document_id}/reingest", response_model=schemas.DocumentUploadOut)
def reingest_document(document_id: int, db: Session = Depends(get_db)):
    """Run extraction and chunking again for an existing document."""
    document = get_or_404(db, document_id)
    try:
        stats = ingest_document(db, document)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="The PDF file is missing from the uploads folder")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Could not read text from this PDF")
    db.refresh(document)
    return build_upload_response(document, stats)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = get_or_404(db, document_id)
    file_name = document.file_path
    delete_chunks(db, document_id)
    db.delete(document)
    db.commit()
    delete_file(file_name)