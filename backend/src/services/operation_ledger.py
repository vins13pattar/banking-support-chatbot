"""Durable idempotency and recovery ledger for simulated side effects."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class IdempotencyConflictError(ValueError):
    """Raised when an operation key is replayed with different arguments."""


@dataclass(frozen=True)
class OperationRecord:
    operation_key: str
    tool_name: str
    request_hash: str
    request: dict[str, Any]
    attempt_number: int
    result: dict[str, Any] | None
    status: str
    external_reference: str | None
    recovery_state: str


def canonical_request_hash(tool_name: str, request: dict[str, Any]) -> str:
    payload = json.dumps(
        {"tool_name": tool_name, "request": request},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SqliteOperationLedger:
    """Small durable ledger used by the credential-free reference runtime.

    The interface is deliberately database-agnostic. A real deployment can
    implement it on PostgreSQL with the operation key as a unique constraint.
    """

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._setup()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _setup(self) -> None:
        path = Path(self.database_path)
        if self.database_path != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS operation_ledger (
                    operation_key TEXT PRIMARY KEY,
                    tool_name TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    status TEXT NOT NULL,
                    external_reference TEXT,
                    recovery_state TEXT NOT NULL
                )
                """
            )

    def get(self, operation_key: str) -> OperationRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM operation_ledger WHERE operation_key = ?",
                (operation_key,),
            ).fetchone()
        if row is None:
            return None
        return OperationRecord(
            operation_key=row["operation_key"],
            tool_name=row["tool_name"],
            request_hash=row["request_hash"],
            request=json.loads(row["request_json"]),
            attempt_number=row["attempt_number"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            status=row["status"],
            external_reference=row["external_reference"],
            recovery_state=row["recovery_state"],
        )

    def start_attempt(
        self,
        operation_key: str,
        tool_name: str,
        request: dict[str, Any],
    ) -> OperationRecord:
        request_hash = canonical_request_hash(tool_name, request)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM operation_ledger WHERE operation_key = ?",
                (operation_key,),
            ).fetchone()
            if row is None:
                connection.execute(
                    """
                    INSERT INTO operation_ledger (
                        operation_key, tool_name, request_hash, request_json,
                        attempt_number, result_json, status, external_reference, recovery_state
                    ) VALUES (?, ?, ?, ?, 1, NULL, 'in_progress', NULL, 'not_started')
                    """,
                    (
                        operation_key,
                        tool_name,
                        request_hash,
                        json.dumps(request, sort_keys=True, default=str),
                    ),
                )
            else:
                if row["request_hash"] != request_hash or row["tool_name"] != tool_name:
                    raise IdempotencyConflictError(
                        "operation key already belongs to a different tool request"
                    )
                if row["status"] not in {"completed", "external_succeeded"}:
                    connection.execute(
                        """
                        UPDATE operation_ledger
                        SET attempt_number = attempt_number + 1, status = 'in_progress'
                        WHERE operation_key = ?
                        """,
                        (operation_key,),
                    )
        record = self.get(operation_key)
        if record is None:  # pragma: no cover - defensive invariant
            raise RuntimeError("operation record was not persisted")
        return record

    def mark_external_success(
        self,
        operation_key: str,
        result: dict[str, Any],
        external_reference: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE operation_ledger
                SET result_json = ?, status = 'external_succeeded',
                    external_reference = ?, recovery_state = 'response_pending'
                WHERE operation_key = ?
                """,
                (
                    json.dumps(result, sort_keys=True, default=str),
                    external_reference,
                    operation_key,
                ),
            )

    def complete(self, operation_key: str, result: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE operation_ledger
                SET result_json = ?, status = 'completed', recovery_state = 'complete'
                WHERE operation_key = ?
                """,
                (json.dumps(result, sort_keys=True, default=str), operation_key),
            )

    def fail(self, operation_key: str, recovery_state: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE operation_ledger
                SET status = 'failed', recovery_state = ?
                WHERE operation_key = ?
                """,
                (recovery_state, operation_key),
            )

    def count_completed(self, tool_name: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM operation_ledger WHERE status = 'completed'"
        params: tuple[str, ...] = ()
        if tool_name:
            query += " AND tool_name = ?"
            params = (tool_name,)
        with self._connect() as connection:
            return int(connection.execute(query, params).fetchone()[0])
