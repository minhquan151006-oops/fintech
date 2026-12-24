"""Persistence adapter for the single-landlord LEASE SMART admin workspace.

Uses Supabase when server-side credentials are configured; otherwise SQLite is
used for local development. Do not rely on local SQLite for durable Streamlit
Cloud storage.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import base64
import json
import os
from pathlib import Path
import sqlite3
from typing import Any


ALLOWED_RECORD_TYPES = {
    "properties",
    "leases",
    "rent_installments",
    "rent_transactions",
    "deposit_transactions",
    "inventory_items",
    "handovers",
    "renewals",
    "lease_versions",
    "document_artifacts",
    "signature_requests",
    "signature_events",
    "blockchain_anchors",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LeaseAdminStore:
    """Small storage adapter shared by local SQLite and Supabase backends."""

    def __init__(
        self,
        supabase_url: str = "",
        supabase_service_key: str = "",
        sqlite_path: str | None = None,
        *,
        supabase_client=None,
        owner_id: str | None = None,
    ) -> None:
        self.supabase = None
        self.owner_id = str(owner_id) if owner_id else None
        self.sqlite_path = Path(
            sqlite_path or os.getenv("LEASE_DB_PATH", "lease_admin.db")
        )

        if supabase_client is not None:
            if not self.owner_id:
                raise RuntimeError("An authenticated Supabase user ID is required for user-scoped storage.")
            self.supabase = supabase_client
            self.backend_name = "Supabase (authenticated + RLS)"
            return

        if bool(supabase_url) != bool(supabase_service_key):
            raise RuntimeError(
                "Cần cấu hình đồng thời SUPABASE_URL và SUPABASE_SERVICE_ROLE_KEY."
            )

        if supabase_url and supabase_service_key:
            self._validate_server_key(supabase_service_key)
            try:
                from supabase import create_client
            except ImportError as exc:
                raise RuntimeError(
                    "Thiếu thư viện supabase. Hãy cài requirements.txt mới nhất."
                ) from exc
            self.supabase = create_client(supabase_url.rstrip("/"), supabase_service_key)
            self.backend_name = "Supabase"
        else:
            self.backend_name = "SQLite (local demo)"
            self._initialize_sqlite()

    @property
    def is_cloud_persistent(self) -> bool:
        return self.supabase is not None

    @staticmethod
    def _validate_server_key(api_key: str) -> None:
        """Reject publishable/anon keys; this server-side store needs elevated credentials."""
        if api_key.startswith("sb_secret_"):
            return
        try:
            parts = api_key.split(".")
            if len(parts) < 2:
                raise ValueError("not a JWT")
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
            if claims.get("role") == "service_role":
                return
        except (ValueError, IndexError, UnicodeDecodeError, json.JSONDecodeError):
            pass
        raise RuntimeError(
            "Supabase admin storage requires a server-side sb_secret_ key or legacy "
            "service_role JWT. Do not use an anon/publishable key."
        )

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.sqlite_path), timeout=20)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_sqlite(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS lease_admin_records (
                    id TEXT PRIMARY KEY,
                    record_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_lease_admin_type_updated
                ON lease_admin_records(record_type, updated_at DESC)
                """
            )

    @staticmethod
    def _validate_record_type(record_type: str) -> None:
        if record_type not in ALLOWED_RECORD_TYPES:
            raise ValueError(f"Unsupported admin record type: {record_type}")

    def list_records(self, record_type: str) -> list[dict[str, Any]]:
        self._validate_record_type(record_type)
        if self.supabase is not None:
            try:
                query = (
                    self.supabase.table("lease_admin_records")
                    .select("id,payload,created_at,updated_at")
                    .eq("record_type", record_type)
                    .order("updated_at", desc=True)
                )
                if self.owner_id:
                    query = query.eq("owner_id", self.owner_id)
                response = query.execute()
            except Exception as exc:
                raise RuntimeError(
                    "Không thể đọc dữ liệu Supabase. Hãy kiểm tra migration "
                    "Supabase migrations 001/002, Auth session and RLS policies."
                ) from exc
            rows = response.data or []
            records = []
            for row in rows:
                payload = row.get("payload") or {}
                if isinstance(payload, str):
                    try:
                        payload = json.loads(payload)
                    except json.JSONDecodeError:
                        payload = {}
                if isinstance(payload, dict):
                    payload.setdefault("id", row.get("id"))
                    records.append(payload)
            return records

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, payload
                FROM lease_admin_records
                WHERE record_type = ?
                ORDER BY updated_at DESC
                """,
                (record_type,),
            ).fetchall()
        records = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict):
                payload.setdefault("id", row["id"])
                records.append(payload)
        return records

    def save_record(self, record_type: str, record: dict[str, Any]) -> dict[str, Any]:
        self._validate_record_type(record_type)
        payload = dict(record)
        record_id = str(payload.get("id") or "").strip()
        if not record_id:
            raise ValueError("Every admin record must have a non-empty id.")
        payload["id"] = record_id
        now = _utc_now()

        if self.supabase is not None:
            try:
                row = {
                    "id": record_id,
                    "record_type": record_type,
                    "payload": payload,
                    "updated_at": now,
                }
                if self.owner_id:
                    row["owner_id"] = self.owner_id
                    payload["owner_id"] = self.owner_id
                    row["payload"] = payload
                self.supabase.table("lease_admin_records").upsert(
                    row,
                    on_conflict="id",
                ).execute()
            except Exception as exc:
                raise RuntimeError(
                    "Không thể lưu dữ liệu Supabase. Kiểm tra migration 002, đăng nhập và RLS."
                ) from exc
            return payload

        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO lease_admin_records (id, record_type, payload, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    record_type = excluded.record_type,
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (record_id, record_type, serialized, now, now),
            )
        return payload

    def delete_record(self, record_type: str, record_id: str) -> None:
        self._validate_record_type(record_type)
        if self.supabase is not None:
            try:
                query = (
                    self.supabase.table("lease_admin_records")
                    .delete()
                    .eq("id", str(record_id))
                    .eq("record_type", record_type)
                )
                if self.owner_id:
                    query = query.eq("owner_id", self.owner_id)
                query.execute()
            except Exception as exc:
                raise RuntimeError("Không thể xóa bản ghi khỏi Supabase.") from exc
            return

        with self._connection() as connection:
            connection.execute(
                "DELETE FROM lease_admin_records WHERE id = ? AND record_type = ?",
                (str(record_id), record_type),
            )
