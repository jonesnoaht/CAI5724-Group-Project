"""Notes and test-result uploads. Ids are opaque and never derived from the filename."""

from __future__ import annotations

import hashlib
import json
import secrets

from .auth import assert_can_access, now_iso
from .errors import InvalidAttachment, RecordNotFound
from .migrations import connect

MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
ALLOWED_CONTENT_TYPES = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/pdf",
        "image/png",
        "image/jpeg",
    }
)
_TEXT_TYPES = frozenset({"text/plain", "text/markdown", "text/csv"})


def save_attachment(store_path, principal, patient_id: str, filename: str, content_type: str, data) -> str:
    current = assert_can_access(store_path, principal, patient_id)
    name = _filename(filename)
    kind = _content_type(content_type)
    body = _body(data)
    _ensure_patient(store_path, patient_id)
    digest = hashlib.sha256(body).hexdigest()
    uploaded_at = now_iso()
    extracted, extraction = _extract(kind, body)
    provenance = {
        "uploaded_by": current.username,
        "role": current.role,
        "sha256": digest,
        "original_name": name,
        "content_type": kind,
        "uploaded_at": uploaded_at,
        "text_extraction": extraction,
    }
    attachment_id = secrets.token_hex(16)
    with connect(store_path) as conn:
        conn.execute(
            """
            INSERT INTO attachments (
                attachment_id, patient_id, original_name, content_type, content_hash,
                byte_size, uploaded_at, uploaded_by, extracted_text, provenance, data
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attachment_id,
                patient_id,
                name,
                kind,
                digest,
                len(body),
                uploaded_at,
                current.username,
                extracted,
                json.dumps(provenance, ensure_ascii=False, separators=(",", ":")),
                body,
            ),
        )
    return attachment_id


def list_attachments(store_path, principal, patient_id: str) -> list:
    assert_can_access(store_path, principal, patient_id)
    _ensure_patient(store_path, patient_id)
    with connect(store_path) as conn:
        rows = conn.execute(
            """
            SELECT attachment_id, original_name, content_type, content_hash, byte_size,
                   uploaded_at, uploaded_by, extracted_text, provenance
            FROM attachments
            WHERE patient_id = ?
            ORDER BY uploaded_at, attachment_id
            """,
            (patient_id,),
        ).fetchall()
        return [_meta(row) for row in rows]


def open_attachment(store_path, principal, patient_id: str, attachment_id: str) -> bytes:
    assert_can_access(store_path, principal, patient_id)
    if not isinstance(attachment_id, str) or not attachment_id:
        raise RecordNotFound(attachment_id)
    with connect(store_path) as conn:
        row = conn.execute(
            """
            SELECT data FROM attachments
            WHERE attachment_id = ? AND patient_id = ?
            """,
            (attachment_id, patient_id),
        ).fetchone()
        if row is None:
            raise RecordNotFound(attachment_id)
        return bytes(row["data"])


def _ensure_patient(store_path, patient_id: str) -> None:
    with connect(store_path) as conn:
        row = conn.execute(
            "SELECT patient_id FROM patients WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()
    if row is None:
        raise RecordNotFound(patient_id)


def _filename(filename) -> str:
    if not isinstance(filename, str) or not filename or "\x00" in filename or len(filename) > 255:
        raise InvalidAttachment("filename is missing or too long")
    return filename


def _content_type(content_type) -> str:
    if not isinstance(content_type, str):
        raise InvalidAttachment("content type is not allowed")
    kind = content_type.split(";", 1)[0].strip().lower()
    if kind not in ALLOWED_CONTENT_TYPES:
        raise InvalidAttachment("content type is not allowed")
    return kind


def _body(data) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise InvalidAttachment("attachment body must be bytes")
    body = bytes(data)
    if len(body) > MAX_ATTACHMENT_BYTES:
        raise InvalidAttachment("attachment is too large")
    return body


def _extract(kind: str, body: bytes) -> tuple[str, str]:
    if kind not in _TEXT_TYPES:
        return "", "not_extracted"
    return body.decode("utf-8", errors="replace"), "utf-8"


def _meta(row) -> dict:
    return {
        "attachment_id": row["attachment_id"],
        "original_name": row["original_name"],
        "content_type": row["content_type"],
        "content_hash": row["content_hash"],
        "byte_size": row["byte_size"],
        "uploaded_at": row["uploaded_at"],
        "uploaded_by": row["uploaded_by"],
        "extracted_text": row["extracted_text"],
        "provenance": json.loads(row["provenance"]),
    }
