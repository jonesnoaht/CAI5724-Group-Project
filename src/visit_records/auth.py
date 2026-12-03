"""Password hashes and expiring sessions for patient and provider principals."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from .errors import AccessDenied
from .migrations import connect

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_DUMMY_SALT = bytes.fromhex("00112233445566778899aabbccddeeff")
_clock = time.time
_session_ttl = 8 * 3600


@dataclass(frozen=True)
class Principal:
    username: str
    role: str
    patient_id: str | None
    token: str
    expires_at: str


def set_clock(clock) -> None:
    """Test hook. Production uses time.time."""
    global _clock
    _clock = time.time if clock is None else clock


def set_session_ttl(seconds: int) -> None:
    global _session_ttl
    if seconds < 0:
        raise ValueError("session_ttl_seconds must be >= 0")
    _session_ttl = int(seconds)


def now_iso() -> str:
    return datetime.fromtimestamp(_clock(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str) -> tuple[str, str, str]:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
    )
    return salt.hex(), digest.hex(), f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}"


def verify_password(password: str, salt_hex: str, hash_hex: str, params: str) -> bool:
    try:
        algo, n_text, r_text, p_text = params.split("$")
        if algo != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_text),
            r=int(r_text),
            p=int(p_text),
        )
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(digest.hex(), hash_hex)


def authenticate(store_path, username, password) -> Principal | None:
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    with connect(store_path) as conn:
        row = conn.execute(
            """
            SELECT username, password_hash, password_salt, hash_params, role, patient_id
            FROM users WHERE username = ?
            """,
            (username,),
        ).fetchone()
        if row is None or not verify_password(
            password, row["password_salt"], row["password_hash"], row["hash_params"]
        ):
            _burn(password)
            return None
        token = secrets.token_urlsafe(32)
        created = now_iso()
        expires = _iso(_clock() + _session_ttl)
        conn.execute(
            """
            INSERT INTO sessions (token, username, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (token, row["username"], expires, created),
        )
        return Principal(
            username=row["username"],
            role=row["role"],
            patient_id=row["patient_id"],
            token=token,
            expires_at=expires,
        )


def logout(store_path, token) -> None:
    if not isinstance(token, str):
        return
    with connect(store_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def current_principal(store_path, token) -> Principal | None:
    if not isinstance(token, str) or not token:
        return None
    with connect(store_path) as conn:
        row = conn.execute(
            """
            SELECT s.token, s.expires_at, u.username, u.role, u.patient_id
            FROM sessions s
            JOIN users u ON u.username = s.username
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if row is None:
            return None
        if _expired(row["expires_at"]):
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None
        return Principal(
            username=row["username"],
            role=row["role"],
            patient_id=row["patient_id"],
            token=row["token"],
            expires_at=row["expires_at"],
        )


def require_principal(store_path, principal) -> Principal:
    token = getattr(principal, "token", None)
    current = current_principal(store_path, token)
    if current is None:
        raise AccessDenied("session expired or unknown")
    return current


def can_access(principal: Principal, patient_id: str) -> bool:
    if principal.role == "provider":
        return True
    return principal.role == "patient" and principal.patient_id == patient_id


def assert_can_access(store_path, principal, patient_id: str) -> Principal:
    current = require_principal(store_path, principal)
    if not can_access(current, patient_id):
        raise AccessDenied("not allowed to access this record")
    return current


def _burn(password: str) -> None:
    hashlib.scrypt(
        password.encode("utf-8"),
        salt=_DUMMY_SALT,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
    )


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _expired(expires_at: str) -> bool:
    try:
        exp = datetime.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    return exp.timestamp() <= _clock()
