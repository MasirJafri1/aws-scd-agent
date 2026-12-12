"""Phase 4 unit tests: storage, ingestion formats, deduplication, and extraction."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pandas as pd
import pymupdf
import pytest
from PIL import Image

from starterkit.config import AppConfig
from starterkit.core.plugins import ServiceContext
from starterkit.db.repository import Repository
from starterkit.domains.productivity.schemas import RawCommitmentInput
from starterkit.services.extraction import commit_confirmed_records, extract_document
from starterkit.services.ingestion import IngestionError, ingest_file
from starterkit.services.storage import (
    LocalStorageAdapter,
    S3StorageAdapter,
    StorageError,
    sanitize_filename,
)


def _make_xlsx_bytes(rows: list[dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    return buf.getvalue()


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=(40, 120, 200))
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_storage_rejects_traversal_empty_and_oversized(tmp_path: Path) -> None:
    storage = LocalStorageAdapter(tmp_path / "uploads", max_upload_bytes=1024)

    with pytest.raises(StorageError, match="Path traversal"):
        sanitize_filename("../../etc/passwd")

    with pytest.raises(StorageError, match="empty"):
        storage.save("productivity", "ws-1", "empty.csv", b"")

    with pytest.raises(StorageError, match="exceeds"):
        storage.save("productivity", "ws-1", "big.csv", b"a" * 2048)


def test_ingest_all_supported_formats_and_deduplication(tmp_path: Path) -> None:
    repo = Repository(f"sqlite:///{(tmp_path / 'ing.db').as_posix()}")
    storage = LocalStorageAdapter(tmp_path / "uploads")

    csv_bytes = b"title,duration_minutes,priority,is_fixed\nDeep Work,60,1,false\n"
    out_csv = ingest_file(repo, storage, "productivity", "ws-1", "tasks.csv", csv_bytes)
    assert not out_csv.is_duplicate
    assert out_csv.parsed.kind == "table"
    assert len(out_csv.parsed.rows) == 1

    # Duplicate upload returns existing document
    out_dup = ingest_file(repo, storage, "productivity", "ws-1", "tasks_copy.csv", csv_bytes)
    assert out_dup.is_duplicate
    assert out_dup.document.id == out_csv.document.id

    # XLSX
    xlsx_bytes = _make_xlsx_bytes(
        [{"title": "Sprint Review", "duration_minutes": 45, "priority": 2, "is_fixed": True}]
    )
    out_xlsx = ingest_file(repo, storage, "productivity", "ws-1", "tasks.xlsx", xlsx_bytes)
    assert out_xlsx.parsed.kind == "table"
    assert out_xlsx.parsed.rows[0]["title"] == "Sprint Review"

    # JSON
    json_bytes = json.dumps(
        [{"title": "Code Review", "duration_minutes": 30, "priority": 2, "is_fixed": False}]
    ).encode("utf-8")
    out_json = ingest_file(repo, storage, "productivity", "ws-1", "tasks.json", json_bytes)
    assert out_json.parsed.kind == "table"

    # PDF
    pdf_bytes = _make_pdf_bytes("Finish API Spec 60m P1")
    out_pdf = ingest_file(repo, storage, "productivity", "ws-1", "notes.pdf", pdf_bytes)
    assert out_pdf.parsed.kind == "text"
    assert "Finish API Spec" in out_pdf.parsed.raw_text

    # PNG
    png_bytes = _make_png_bytes()
    out_png = ingest_file(repo, storage, "productivity", "ws-1", "scan.png", png_bytes)
    assert out_png.parsed.kind == "image"
    assert out_png.parsed.image_info["width"] == 32

    # TXT
    out_txt = ingest_file(repo, storage, "productivity", "ws-1", "notes.txt", b"Meeting at 2 PM")
    assert out_txt.parsed.kind == "text"


def test_ingest_rejects_corrupt_and_unsupported_files(tmp_path: Path) -> None:
    repo = Repository(f"sqlite:///{(tmp_path / 'bad.db').as_posix()}")
    storage = LocalStorageAdapter(tmp_path / "uploads")

    with pytest.raises(IngestionError, match="Unsupported file extension"):
        ingest_file(repo, storage, "productivity", "ws-1", "malware.exe", b"MZ...")

    with pytest.raises(IngestionError, match="Corrupt or unreadable PDF"):
        ingest_file(repo, storage, "productivity", "ws-1", "bad.pdf", b"not a pdf")

    with pytest.raises(IngestionError, match="Corrupt or unreadable image"):
        ingest_file(repo, storage, "productivity", "ws-1", "bad.png", b"not a png")

    with pytest.raises(IngestionError, match="Corrupt or invalid JSON"):
        ingest_file(repo, storage, "productivity", "ws-1", "bad.json", b"{invalid")


def test_extraction_validation_repair_and_confirmation(tmp_path: Path) -> None:
    repo = Repository(f"sqlite:///{(tmp_path / 'ext.db').as_posix()}")
    storage = LocalStorageAdapter(tmp_path / "uploads")
    cfg = AppConfig(agent_mode="offline")
    ctx = ServiceContext(config=cfg, domain="productivity", workspace="ws-1", session_id="s1")
    ctx.repo = repo
    ctx.storage = storage

    # CSV with 1 valid row and 1 invalid/ambiguous row (missing duration_minutes)
    csv_bytes = (
        b"title,duration_minutes,priority,is_fixed\n"
        b"Deep Work,60,1,false\n"
        b"Missing Duration,,2,false\n"
    )
    outcome = ingest_file(repo, storage, "productivity", "ws-1", "mixed.csv", csv_bytes)
    res = extract_document(outcome.document, RawCommitmentInput, ctx, parsed=outcome.parsed)
    assert len(res.records) == 1
    assert len(res.unverified_fields) == 1
    assert res.requires_confirmation is True
    assert res.provenance[0]["source_ref"] == "row #1"

    # Unverified records are not yet in DomainRecord
    assert repo.list_domain_records("productivity", "ws-1", "commitments") == []

    # Confirming valid records persists them
    saved_ids = commit_confirmed_records(
        repo, outcome.document, "commitments", res.records, external_key_field="title"
    )
    assert len(saved_ids) == 1
    assert len(repo.list_domain_records("productivity", "ws-1", "commitments")) == 1

    # PDF with malformed model JSON -> 1 repair attempt -> still fails cleanly
    pdf_out = ingest_file(
        repo, storage, "productivity", "ws-1", "rep.pdf", _make_pdf_bytes("Finish API Spec 60m")
    )
    calls = {"n": 0}

    def bad_caller(_p: str, _s: str) -> str:
        calls["n"] += 1
        return "not json at all"

    bad_res = extract_document(
        pdf_out.document,
        RawCommitmentInput,
        ctx,
        parsed=pdf_out.parsed,
        model_caller=bad_caller,
    )
    assert calls["n"] == 2
    assert bad_res.error is not None
    assert bad_res.records == []

    # PDF where repair attempt returns valid JSON
    repair_calls = {"n": 0}

    def repair_caller(_p: str, _s: str) -> str:
        repair_calls["n"] += 1
        if repair_calls["n"] == 1:
            return "{broken"
        return json.dumps(
            [{"title": "Finish API Spec", "duration_minutes": 60, "priority": 1, "is_fixed": False}]
        )

    ok_res = extract_document(
        pdf_out.document,
        RawCommitmentInput,
        ctx,
        parsed=pdf_out.parsed,
        model_caller=repair_caller,
    )
    assert repair_calls["n"] == 2
    assert ok_res.error is None
    assert len(ok_res.records) == 1


def test_s3_storage_adapter_mocked_roundtrip() -> None:
    store: dict[tuple[str, str], bytes] = {}

    class FakeS3Client:
        def put_object(self, Bucket: str, Key: str, Body: bytes, ServerSideEncryption: str) -> None:
            assert ServerSideEncryption == "AES256"
            store[(Bucket, Key)] = Body

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            return {"Body": io.BytesIO(store[(Bucket, Key)])}

    adapter = S3StorageAdapter(
        bucket="my-private-bucket",
        prefix="ua/",
        s3_client=FakeS3Client(),
    )
    obj = adapter.save("productivity", "ws-1", "tasks.csv", b"title,duration_minutes\nWork,30\n")
    assert obj.storage_uri.startswith("s3://my-private-bucket/ua/productivity/ws-1/")
    assert adapter.read(obj.storage_uri) == b"title,duration_minutes\nWork,30\n"
