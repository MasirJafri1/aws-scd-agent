"""Shared document ingestion: validation, parsing, deduplication, and provenance."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import pymupdf
from PIL import Image, UnidentifiedImageError

from starterkit.db.models import DocumentRecord
from starterkit.db.repository import Repository, safe_json_dumps
from starterkit.services.storage import StorageAdapter, StorageError, compute_sha256

SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".csv": "text/csv",
    ".json": "application/json",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
}

MAX_TABLE_ROWS = 5000
MAX_PDF_PAGES = 50


class IngestionError(ValueError):
    """Raised when an uploaded document fails format or content validation."""


@dataclass
class ParsedContent:
    kind: str  # table | text | image
    rows: list[dict[str, Any]] = field(default_factory=list)
    pages: list[dict[str, Any]] = field(default_factory=list)  # [{page: int, text: str}]
    image_info: dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""


@dataclass
class IngestionOutcome:
    document: DocumentRecord
    is_duplicate: bool
    parsed: ParsedContent


def parse_document_bytes(filename: str, content: bytes) -> tuple[str, ParsedContent]:
    """Validate extension and parse bytes into structured rows, pages, or image metadata."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise IngestionError(
            f"Unsupported file extension '{ext}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    mime_type = SUPPORTED_EXTENSIONS[ext]

    if ext == ".csv":
        try:
            df = pd.read_csv(io.BytesIO(content))
        except Exception as exc:
            raise IngestionError(f"Corrupt or unreadable CSV: {exc}") from exc
        if len(df) > MAX_TABLE_ROWS:
            raise IngestionError(f"CSV row count ({len(df)}) exceeds limit ({MAX_TABLE_ROWS}).")
        rows = df.where(pd.notnull(df), None).to_dict(orient="records")
        return mime_type, ParsedContent(kind="table", rows=rows)

    if ext == ".xlsx":
        try:
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        except Exception as exc:
            raise IngestionError(f"Corrupt or unreadable XLSX: {exc}") from exc
        if len(df) > MAX_TABLE_ROWS:
            raise IngestionError(f"XLSX row count ({len(df)}) exceeds limit ({MAX_TABLE_ROWS}).")
        rows = df.where(pd.notnull(df), None).to_dict(orient="records")
        return mime_type, ParsedContent(kind="table", rows=rows)

    if ext == ".json":
        try:
            data = json.loads(content.decode("utf-8"))
        except Exception as exc:
            raise IngestionError(f"Corrupt or invalid JSON: {exc}") from exc
        if isinstance(data, list):
            if len(data) > MAX_TABLE_ROWS:
                raise IngestionError(f"JSON record count ({len(data)}) exceeds {MAX_TABLE_ROWS}.")
            rows = [r if isinstance(r, dict) else {"value": r} for r in data]
            return mime_type, ParsedContent(kind="table", rows=rows)
        if isinstance(data, dict):
            return mime_type, ParsedContent(
                kind="table",
                rows=[data],
                raw_text=json.dumps(data, ensure_ascii=False),
            )
        raise IngestionError("JSON root must be an object or array of objects.")

    if ext == ".txt":
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise IngestionError(f"Text file is not valid UTF-8: {exc}") from exc
        return mime_type, ParsedContent(
            kind="text",
            pages=[{"page": 1, "text": text}],
            raw_text=text,
        )

    if ext == ".pdf":
        try:
            doc = pymupdf.open(stream=content, filetype="pdf")
        except Exception as exc:
            raise IngestionError(f"Corrupt or unreadable PDF: {exc}") from exc
        try:
            if doc.page_count == 0:
                raise IngestionError("PDF contains zero pages.")
            if doc.page_count > MAX_PDF_PAGES:
                raise IngestionError(
                    f"PDF page count ({doc.page_count}) exceeds limit ({MAX_PDF_PAGES})."
                )
            pages = []
            for idx in range(doc.page_count):
                page_text = doc.load_page(idx).get_text("text") or ""
                pages.append({"page": idx + 1, "text": page_text.strip()})
            combined = "\n\n".join(
                f"[Page {p['page']}]\n{p['text']}" for p in pages if p["text"]
            )
            return mime_type, ParsedContent(kind="text", pages=pages, raw_text=combined)
        finally:
            doc.close()

    # Images (.png, .jpg, .jpeg)
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
        with Image.open(io.BytesIO(content)) as img2:
            info = {"format": img2.format, "width": img2.width, "height": img2.height}
    except (UnidentifiedImageError, Exception) as exc:
        raise IngestionError(f"Corrupt or unreadable image: {exc}") from exc
    return mime_type, ParsedContent(kind="image", image_info=info)


def ingest_file(
    repo: Repository,
    storage: StorageAdapter,
    domain: str,
    workspace: str,
    filename: str,
    content: bytes,
) -> IngestionOutcome:
    """Validate, deduplicate by SHA-256, store, and register a DocumentRecord."""
    if not content:
        raise IngestionError("Uploaded file is empty.")

    digest = compute_sha256(content)
    mime_type, parsed = parse_document_bytes(filename, content)

    existing = repo.find_document_by_hash(digest, domain, workspace)
    if existing is not None:
        return IngestionOutcome(document=existing, is_duplicate=True, parsed=parsed)

    try:
        stored = storage.save(domain, workspace, filename, content)
    except StorageError as exc:
        raise IngestionError(str(exc)) from exc

    meta = {
        "kind": parsed.kind,
        "row_count": len(parsed.rows),
        "page_count": len(parsed.pages),
        "image_info": parsed.image_info,
        "untrusted_data": True,
    }
    record = DocumentRecord(
        id=stored.doc_id,
        domain=domain,
        workspace=workspace,
        filename=stored.safe_filename,
        sha256=stored.sha256,
        mime_type=mime_type,
        size_bytes=stored.size_bytes,
        storage_uri=stored.storage_uri,
        source_metadata_json=safe_json_dumps(meta),
        status="uploaded",
    )
    saved = repo.add_document(record)
    return IngestionOutcome(document=saved, is_duplicate=False, parsed=parsed)
