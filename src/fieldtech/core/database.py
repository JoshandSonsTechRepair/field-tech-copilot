from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fieldtech.core.models import Assessment, DiagnosticCase, utc_now

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    state_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_updated_at ON cases(updated_at DESC);

CREATE TABLE IF NOT EXISTS case_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_case_events_case_id ON case_events(case_id, id);

CREATE TABLE IF NOT EXISTS knowledge_cards (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    checksum TEXT NOT NULL,
    indexed_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
    card_id UNINDEXED,
    title,
    topics,
    body,
    tokenize='porter unicode61'
);

CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class CaseChanged(Exception):
    """Another request changed or deleted the case before this write."""


CASE_STATE_QUERY = """
SELECT cases.state_json, (
    SELECT event_type FROM case_events
     WHERE case_id = cases.id AND event_type IN (
        'case.created', 'observation.recorded', 'test.completed',
        'assessment.requested', 'assessment.accepted', 'assessment.rejected'
     )
     ORDER BY id DESC LIMIT 1
) AS latest_event FROM cases
"""


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def save_case(
        self,
        case: DiagnosticCase,
        event_type: str | None = None,
        event_payload: dict[str, object] | None = None,
        *,
        expected_updated_at: datetime | None = None,
    ) -> DiagnosticCase:
        # updated_at doubles as the compare-and-swap token, even on a coarse system clock.
        stamp = max(utc_now(), case.updated_at + timedelta(microseconds=1))
        saved = case.model_copy(update={"updated_at": stamp})
        values = (
            saved.title, saved.status.value, saved.model_dump_json(), stamp.isoformat(), saved.id,
        )
        with self.connect() as connection:
            if expected_updated_at is None:
                write = connection.execute(
                    """INSERT INTO cases(title, status, state_json, updated_at, id, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                         title=excluded.title, status=excluded.status,
                         state_json=excluded.state_json, updated_at=excluded.updated_at
                       WHERE cases.updated_at=? AND ?""",
                    (
                        *values, saved.created_at.isoformat(), case.updated_at.isoformat(),
                        event_type != "case.created",
                    ),
                )
            else:
                # Updates to an existing case cannot recreate a deleted row.
                write = connection.execute(
                    """UPDATE cases SET title=?, status=?, state_json=?, updated_at=?
                       WHERE id=? AND updated_at=?""",
                    (*values, expected_updated_at.isoformat()),
                )
            if write.rowcount != 1:
                raise CaseChanged(saved.id)
            if event_type:
                connection.execute(
                    """
                    INSERT INTO case_events(case_id, event_type, payload_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        case.id,
                        event_type,
                        json.dumps(event_payload or {}, default=str),
                        utc_now().isoformat(),
                    ),
                )
        case.updated_at = stamp
        return case

    @staticmethod
    def _read_case(row: sqlite3.Row) -> DiagnosticCase:
        case = DiagnosticCase.model_validate_json(row["state_json"])
        if "assessment_status" in case.model_fields_set:
            return case
        # Older builds saved evidence together with the previous recommendation. An
        # interrupted refresh can leave that recommendation in SQLite with no error.
        event = row["latest_event"]
        if case.last_error or event == "assessment.rejected":
            case.reject_assessment("The previous assessment failed. Reassess the saved evidence.")
        elif case.assessment and (
            event == "assessment.accepted"
            or (event is None and not case.observations and not case.completed_tests)
        ):
            case.assessment_status = "accepted"
        else:
            case.await_assessment()
        return case

    def get_case(self, case_id: str) -> DiagnosticCase | None:
        with self.connect() as connection:
            row = connection.execute(
                CASE_STATE_QUERY + " WHERE cases.id = ?", (case_id,)
            ).fetchone()
        return self._read_case(row) if row else None

    def list_cases(self) -> list[DiagnosticCase]:
        with self.connect() as connection:
            rows = connection.execute(
                CASE_STATE_QUERY + " ORDER BY cases.updated_at DESC"
            ).fetchall()
        return [self._read_case(row) for row in rows]

    def previous_assessment(self, case_id: str) -> Assessment | None:
        """Historical model context only, never an actionable case snapshot."""
        with self.connect() as connection:
            row = connection.execute(
                """SELECT payload_json FROM case_events
                   WHERE case_id=? AND event_type='assessment.accepted'
                   ORDER BY id DESC LIMIT 1""",
                (case_id,),
            ).fetchone()
        previous = json.loads(row["payload_json"]).get("assessment") if row else None
        return Assessment.model_validate(previous) if previous else None

    def delete_case(self, case_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute("DELETE FROM cases WHERE id = ?", (case_id,))
        return cursor.rowcount > 0

    def count_knowledge_cards(self) -> int:
        with self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM knowledge_cards").fetchone()
        return int(row["count"])

    def get_meta(self, key: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT value FROM app_meta WHERE key = ?", (key,)
            ).fetchone()
        return str(row["value"]) if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO app_meta(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (key, value),
            )
