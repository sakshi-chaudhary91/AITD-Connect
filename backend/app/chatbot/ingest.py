"""
PDF ingestion for the chatbot.

Pipeline: PDF -> per page segments (paragraph text and tables) -> chunks -> database.

Tables are kept as rows ("cell | cell | cell") so that a value stays next to its
column header, and each table chunk carries the heading that appeared just before
the table (for example "SEMESTER- VII"). The page number is stored with every
chunk so that answers can cite their source.
"""
import re
from pathlib import Path

import pymupdf
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .. import models
from ..config import UPLOAD_DIR

CHUNK_SIZE = 800          # max characters for a normal text chunk
CHUNK_OVERLAP = 120       # characters shared between neighbouring text chunks
TABLE_CHUNK_SIZE = 2500   # tables get more room so rows stay with their headers
CAPTION_CHARS = 150       # how much of the preceding heading is attached to a table
MIN_PAGE_CHARS = 20       # pages with less text than this count as scanned or empty

# The Hindi danda is included so Hindi sentences split in a natural place.
splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", "\u0964", ". ", " ", ""],
)

Segment = tuple[str, object]  # ("text", str) or ("table", list[list[str]])


# ---------- Cleaning ----------
def clean_paragraph(text: str) -> str:
    """Join the hard line breaks of the PDF layout into one flowing paragraph."""
    text = text.replace("\x00", " ")
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def clean_cell(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\x00", " ")).strip()


def table_rows(table) -> list[list[str]]:
    rows = []
    for raw in table.extract():
        row = [clean_cell(cell) for cell in raw]
        if any(row):
            rows.append(row)
    return rows


def overlap_ratio(block: tuple, bbox: tuple) -> float:
    """Fraction of the block's area that lies inside the bbox."""
    x0, y0 = max(block[0], bbox[0]), max(block[1], bbox[1])
    x1, y1 = min(block[2], bbox[2]), min(block[3], bbox[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    area = (block[2] - block[0]) * (block[3] - block[1])
    return ((x1 - x0) * (y1 - y0)) / area if area > 0 else 0.0


# ---------- Extraction ----------
def extract_segments(page) -> list[Segment]:
    """Split one page into paragraph text and tables, in reading order."""
    try:
        found = list(page.find_tables().tables)
    except Exception:
        found = []  # table detection must never break ingestion

    tables = []
    for table in found:
        rows = table_rows(table)
        if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
            tables.append((tuple(table.bbox), rows))

    items = [(bbox[1], "table", rows) for bbox, rows in tables]
    for block in page.get_text("blocks", sort=True):
        if block[6] != 0:  # skip image blocks
            continue
        text = clean_paragraph(block[4])
        if not text:
            continue
        if any(overlap_ratio(block[:4], bbox) > 0.5 for bbox, _ in tables):
            continue  # this text is already inside a table
        items.append((block[1], "text", text))
    items.sort(key=lambda item: item[0])

    # Merge neighbouring text blocks so headings stay with their paragraph.
    segments: list[Segment] = []
    for _, kind, payload in items:
        if kind == "text" and segments and segments[-1][0] == "text":
            segments[-1] = ("text", segments[-1][1] + "\n\n" + payload)
        else:
            segments.append((kind, payload))
    return segments


def extract_pages(pdf_path: Path) -> list[tuple[int, list[Segment]]]:
    """Return [(page_number, segments)], page numbers start at 1."""
    with pymupdf.open(pdf_path) as pdf:
        return [(number, extract_segments(page)) for number, page in enumerate(pdf, start=1)]


def segments_length(segments: list[Segment]) -> int:
    total = 0
    for kind, payload in segments:
        total += len(payload) if kind == "text" else sum(len(c) for r in payload for c in r)
    return total


# ---------- Chunking ----------
def header_row_count(rows: list[list[str]]) -> int:
    """
    Tables with merged headers span two or more rows. A row whose first cell is
    empty directly under the header is treated as a continuation of the header.
    """
    count = 1
    while count < len(rows) - 1 and not rows[count][0]:
        count += 1
    return count


def table_chunks(rows: list[list[str]], caption: str) -> list[str]:
    """Pack table rows into chunks. The header rows are repeated if the table is split."""
    caption = re.sub(r"\s+", " ", caption).strip()
    prefix = f"[Table] {caption}\n" if caption else "[Table]\n"
    lines = [" | ".join(row) for row in rows]
    n_header = header_row_count(rows)
    header = "\n".join(lines[:n_header])
    body = lines[n_header:]
    limit = max(TABLE_CHUNK_SIZE - len(prefix) - len(header) - 1, 200)

    chunks, current, used = [], [], 0
    for line in body:
        if current and used + len(line) + 1 > limit:
            chunks.append(prefix + header + "\n" + "\n".join(current))
            current, used = [], 0
        current.append(line)
        used += len(line) + 1
    if current:
        chunks.append(prefix + header + "\n" + "\n".join(current))
    return chunks


def chunk_page(segments: list[Segment], last_text: str) -> tuple[list[str], str]:
    """
    Turn the segments of one page into chunks. last_text is the most recent
    paragraph text seen so far (it may come from the previous page) and is used
    as the caption of a table. Returns (chunks, updated last_text).
    """
    chunks: list[str] = []
    for kind, payload in segments:
        if kind == "text":
            chunks.extend(p.strip() for p in splitter.split_text(payload) if p.strip())
            last_text = payload
        else:
            chunks.extend(table_chunks(payload, last_text[-CAPTION_CHARS:].strip()))
    return chunks, last_text


# ---------- Database ----------
def delete_chunks(db: Session, document_id: int) -> None:
    db.execute(delete(models.DocumentChunk)
               .where(models.DocumentChunk.document_id == document_id))


def ingest_document(db: Session, document: models.Document) -> dict:
    """
    Extract, chunk and store a document. Existing chunks of the same document
    are replaced, so this is safe to run again.
    Returns {"pages": int, "empty_pages": int, "chunks": int}.
    """
    pdf_path = UPLOAD_DIR / document.file_path
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {document.file_path}")

    pages = extract_pages(pdf_path)
    delete_chunks(db, document.id)

    chunk_count = 0
    empty_pages = 0
    last_text = ""
    for page_number, segments in pages:
        if segments_length(segments) < MIN_PAGE_CHARS:
            empty_pages += 1
            continue
        chunks, last_text = chunk_page(segments, last_text)
        for text in chunks:
            db.add(models.DocumentChunk(
                document_id=document.id,
                page_number=page_number,
                chunk_index=chunk_count,
                text=text,
            ))
            chunk_count += 1

    document.num_chunks = chunk_count
    document.ingested = chunk_count > 0
    db.commit()
    return {"pages": len(pages), "empty_pages": empty_pages, "chunks": chunk_count}