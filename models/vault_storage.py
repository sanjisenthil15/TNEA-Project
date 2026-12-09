"""
=============================================================
TNEA Career Insight Navigator — Private Document Vault Storage
=============================================================
Provides persistent, private storage for student certificates:
  1. Supabase Storage (Private Bucket via Service Role Key) when configured
  2. PostgreSQL Private Blob Store when DATABASE_URL is configured
  3. Local private filesystem (storage/vault/) for local development/testing
"""

import os
import logging
from pathlib import Path
from typing import Optional

import requests

from models.database import (
    is_postgres_enabled,
    save_vault_blob,
    get_vault_blob,
    delete_vault_blob,
)

logger = logging.getLogger("vault_storage")

BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL_VAULT_DIR = BASE_DIR / "storage" / "vault"
LOCAL_VAULT_DIR.mkdir(parents=True, exist_ok=True)

_bucket_checked = False


def _sanitize_storage_key(storage_key: str) -> str:
    """Prevents path traversal by enforcing a flat, basename-only storage key."""
    if not storage_key or "/" in storage_key or "\\" in storage_key or ".." in storage_key:
        raise ValueError("Invalid storage key")
    safe = os.path.basename(storage_key.strip())
    if not safe or safe in (".", ".."):
        raise ValueError("Invalid storage key")
    return safe


def is_supabase_storage_configured() -> bool:
    if os.environ.get("TNEA_DB_PATH", "").strip():
        return False
    return bool(
        os.environ.get("SUPABASE_URL", "").strip()
        and os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )


def get_vault_backend_name() -> str:
    if is_supabase_storage_configured():
        return "supabase_storage"
    if is_postgres_enabled():
        return "postgres_blobs"
    return "local_disk"


def _supabase_headers() -> dict:
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip()
    return {
        "Authorization": f"Bearer {key}",
        "apikey": key,
    }


def _supabase_base() -> tuple[str, str]:
    url = os.environ["SUPABASE_URL"].strip().rstrip("/")
    bucket = os.environ.get("SUPABASE_VAULT_BUCKET", "student-vault").strip() or "student-vault"
    return url, bucket


def _ensure_private_supabase_bucket() -> None:
    global _bucket_checked
    if _bucket_checked:
        return
    url, bucket = _supabase_base()
    try:
        resp = requests.post(
            f"{url}/storage/v1/bucket",
            headers={**_supabase_headers(), "Content-Type": "application/json"},
            json={"id": bucket, "name": bucket, "public": False},
            timeout=10,
        )
        if resp.status_code in (200, 201, 409):
            _bucket_checked = True
        else:
            logger.warning("Supabase bucket check returned %s", resp.status_code)
    except Exception as exc:
        logger.warning("Supabase bucket check failed: %s", exc)


def save_vault_file(storage_key: str, file_bytes: bytes, mime_type: str) -> None:
    safe_key = _sanitize_storage_key(storage_key)

    if is_supabase_storage_configured():
        _ensure_private_supabase_bucket()
        url, bucket = _supabase_base()
        resp = requests.post(
            f"{url}/storage/v1/object/{bucket}/{safe_key}",
            headers={
                **_supabase_headers(),
                "Content-Type": mime_type,
                "x-upsert": "true",
            },
            data=file_bytes,
            timeout=20,
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase upload failed ({resp.status_code})")
        return

    if is_postgres_enabled():
        save_vault_blob(safe_key, mime_type, file_bytes)
        return

    LOCAL_VAULT_DIR.mkdir(parents=True, exist_ok=True)
    target_path = (LOCAL_VAULT_DIR / safe_key).resolve()
    base_resolved = LOCAL_VAULT_DIR.resolve()
    if not str(target_path).startswith(str(base_resolved)):
        raise ValueError("Invalid local vault path")
    with open(target_path, "wb") as fh:
        fh.write(file_bytes)


def read_vault_file(storage_key: str) -> Optional[bytes]:
    safe_key = _sanitize_storage_key(storage_key)

    if is_supabase_storage_configured():
        url, bucket = _supabase_base()
        resp = requests.get(
            f"{url}/storage/v1/object/{bucket}/{safe_key}",
            headers=_supabase_headers(),
            timeout=20,
        )
        if resp.status_code == 200:
            return resp.content
        if resp.status_code == 404:
            return None
        logger.warning("Supabase read returned %s", resp.status_code)
        return None

    if is_postgres_enabled():
        return get_vault_blob(safe_key)

    target_path = (LOCAL_VAULT_DIR / safe_key).resolve()
    base_resolved = LOCAL_VAULT_DIR.resolve()
    if not str(target_path).startswith(str(base_resolved)) or not target_path.exists():
        return None
    with open(target_path, "rb") as fh:
        return fh.read()


def remove_vault_file(storage_key: str) -> None:
    if not storage_key:
        return
    try:
        safe_key = _sanitize_storage_key(storage_key)
    except ValueError:
        return

    if is_supabase_storage_configured():
        url, bucket = _supabase_base()
        try:
            requests.delete(
                f"{url}/storage/v1/object/{bucket}",
                headers={**_supabase_headers(), "Content-Type": "application/json"},
                json={"prefixes": [safe_key]},
                timeout=15,
            )
        except Exception as exc:
            logger.warning("Supabase delete failed: %s", exc)
        return

    if is_postgres_enabled():
        try:
            delete_vault_blob(safe_key)
        except Exception as exc:
            logger.warning("Postgres blob delete failed: %s", exc)
        return

    target_path = (LOCAL_VAULT_DIR / safe_key).resolve()
    base_resolved = LOCAL_VAULT_DIR.resolve()
    if str(target_path).startswith(str(base_resolved)) and target_path.exists():
        try:
            os.remove(target_path)
        except OSError:
            pass
