"""
PDF ingestion for the chatbot.

Pipeline: PDF -> text per page -> overlapping chunks -> stored in the database.
The page number is kept with every chunk so answers can cite their source.
"""
import re
from pathlib import Path

import pymupdf
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .. import models
from ..config import UPLOAD_DIR

CHUNK_SIZE = 800       # characters per chunk
CHUNK_OVERLAP = 120    # characters shared between neighbouring chunks
MIN_PAGE_CHARS = 20    # pages with less text than this are treated as scanned or empty

# The Hindi danda is included so Hindi sentences split in a natural place.
splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", "\u0964", ". ", " ", ""],
)


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Return a list of (page_number, cleaned_text), page numbers start at 1."""
    pages = []
    with pymupdf.open(pdf_path) as pdf:
        for number, page in enumerate(pdf, start=1):
            pages.append((number, clean_text(page.get_text())))
    return pages


def delete_chunks(db: Session, document_id: int) -> None:
    db.execute(delete(models.DocumentChunk)
               .where(models.DocumentChunk.document_id == document_id))


def ingest_document(db: Session, document: models.Document) -> dict:
    """
    Extract, chunk and store a document. Existing chunks of the same
    document are replaced, so this is safe to run again.
    Returns {"pages": int, "empty_pages": int, "chunks": int}.
    """
    pdf_path = UPLOAD_DIR / document.file_path
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {document.file_path}")

    pages = extract_pages(pdf_path)
    delete_chunks(db, document.id)

    chunk_count = 0
    empty_pages = 0
    for page_number, text in pages:
        if len(text) < MIN_PAGE_CHARS:
            empty_pages += 1
            continue
        for piece in splitter.split_text(text):
            piece = piece.strip()
            if not piece:
                continue
            db.add(models.DocumentChunk(
                document_id=document.id,
                page_number=page_number,
                chunk_index=chunk_count,
                text=piece,
            ))
            chunk_count += 1

    document.num_chunks = chunk_count
    document.ingested = chunk_count > 0
    db.commit()
    return {"pages": len(pages), "empty_pages": empty_pages, "chunks": chunk_count}