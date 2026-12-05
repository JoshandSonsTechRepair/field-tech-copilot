import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from fieldtech.core.database import Database
from fieldtech.core.models import Assessment, CaseStatus, DiagnosticCase, Observation
from fieldtech.core.service import CaseNotFound, DiagnosticService, InvalidCaseAction
from fieldtech.knowledge.store import KnowledgeSnippet, KnowledgeStore
from fieldtech.providers.mock import MockDiagnosticModel


class SlowModel(MockDiagnosticModel):
    """Release this provider only after the other database client has finished its work."""

    def __init__(self, *, fail: bool = False) -> None:
        self.entered = Event()
        self.release = Event()
        self.fail = fail

    def assess(self, case: DiagnosticCase, knowledge: list[KnowledgeSnippet]) -> Assessment:
        self.entered.set()
        if not self.release.wait(timeout=10):
            raise RuntimeError("The test did not release the provider")
        if self.fail:
            raise TimeoutError("Synthetic model deadline exceeded")
        return super().assess(case, knowledge)


def open_notebook(path: Path, model: MockDiagnosticModel | None = None) -> DiagnosticService:
    database = Database(path)
    database.initialize()
    return DiagnosticService(database, KnowledgeStore(database), model or MockDiagnosticModel())


def events(service: DiagnosticService, case_id: str) -> list[str]:
    with service.database.connect() as connection:
        rows = connection.execute(
            "SELECT event_type FROM case_events WHERE case_id = ? ORDER BY id", (case_id,)
        )
        return [row["event_type"] for row in rows]


def test_model_cannot_reissue_an_old_completion_id(tmp_path: Path) -> None:
    class ReusingModel(MockDiagnosticModel):
        def assess(self, case: DiagnosticCase, knowledge: list[KnowledgeSnippet]) -> Assessment:
            answer = super().assess(case, knowledge)
            answer.next_test.id = "same-proposal"
            answer.generated_at = datetime(2000, 1, 1, tzinfo=UTC)
            return answer

    service = open_notebook(tmp_path / "notebook.db", ReusingModel())
    case = service.create_case("The monitor shows no signal")
    original = case.assessment.next_test.id
    new = service.add_observation(case.id, "The monitor menu opens")

    assert new.assessment.next_test.id not in {original, "same-proposal"}
    assert new.assessment.generated_at >= case.created_at
    with pytest.raises(InvalidCaseAction):
        service.complete_test(case.id, original, "Submitted from the previous screen")


def test_timeout_after_completion_preserves_result_and_rejects_repeat(tmp_path: Path) -> None:
    path = tmp_path / "notebook.db"
    reader = open_notebook(path)
    case = reader.create_case("Training laptop loses Wi-Fi")
    proposal = case.assessment.next_test
    model = SlowModel(fail=True)
    writer = open_notebook(path, model)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(writer.complete_test, case.id, proposal.id, "Only the laptop drops")
        try:
            assert model.entered.wait(timeout=5)
            pending = reader.get_case(case.id)
            assert pending.assessment_status == "pending"
            assert pending.assessment is None and pending.last_error is None
            assert reader.list_cases() == [pending]
            assert case.assessment.summary not in reader.export_markdown(case.id)
            assert [test.result for test in pending.completed_tests] == ["Only the laptop drops"]
            with pytest.raises(InvalidCaseAction):
                reader.complete_test(case.id, proposal.id, "Duplicate while still reasoning")
        finally:
            model.release.set()
        failed = future.result(timeout=5)

    assert failed.assessment_status == "failed"
    assert failed.last_error
    assert failed.assessment.next_test is None and failed.assessment.intervention is None
    assert reader.list_cases()[0].assessment_status == "failed"
    with pytest.raises(InvalidCaseAction):
        reader.complete_test(case.id, proposal.id, "Duplicate after the timeout")
    assert events(reader, case.id).count("test.completed") == 1
    assert "Only the laptop drops" in reader.export_markdown(case.id)

    retried = reader.refresh_assessment(reader.get_case(case.id))
    assert retried.assessment_status == "accepted" and retried.last_error is None
    assert retried.assessment.next_test.key != proposal.key
    assert [test.proposal.id for test in retried.completed_tests] == [proposal.id]
    assert reader.get_case(case.id).assessment == retried.assessment


@pytest.mark.parametrize("late_failure", [False, True], ids=["late-answer", "late-error"])
def test_newer_evidence_wins_over_in_flight_refresh(tmp_path: Path, late_failure: bool) -> None:
    path = tmp_path / "notebook.db"
    current = open_notebook(path)
    case = current.create_case("Practice laptop lost its connection")
    model = SlowModel(fail=late_failure)
    older = open_notebook(path, model)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(older.refresh_assessment, older.get_case(case.id))
        try:
            assert model.entered.wait(timeout=5)
            pending = current.get_case(case.id)
            assert pending.assessment_status == "pending" and pending.assessment is None
            revised = current.add_observation(case.id, "Ethernet works on this laptop")
            assert revised.assessment_status == "accepted"
            history = events(current, case.id)
            assert not future.done()
        finally:
            model.release.set()
        returned = future.result(timeout=5)

    stored = current.get_case(case.id)
    assert stored == revised == returned
    assert stored.observations[-1].text == "Ethernet works on this laptop"
    assert stored.last_error is None
    assert events(current, case.id) == history


@pytest.mark.parametrize("operation", ["close", "delete"])
def test_case_lifecycle_change_survives_in_flight_reasoning(tmp_path: Path, operation: str) -> None:
    path = tmp_path / "notebook.db"
    current = open_notebook(path)
    case = current.create_case("Practice display loses signal")
    model = SlowModel()
    older = open_notebook(path, model)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(older.add_observation, case.id, "The monitor menu is visible")
        try:
            assert model.entered.wait(timeout=5)
            pending = current.get_case(case.id)
            assert pending.assessment is None
            assert pending.observations[-1].text == "The monitor menu is visible"
            if operation == "close":
                current.close_case(case.id)
            else:
                assert current.delete_case(case.id)
            history = events(current, case.id)
            assert not future.done()
        finally:
            model.release.set()
        if operation == "delete":
            with pytest.raises(CaseNotFound):
                future.result(timeout=5)
            assert current.list_cases() == []
        else:
            closed = future.result(timeout=5)
            assert closed == current.get_case(case.id)
            assert closed.status == CaseStatus.CLOSED
            with pytest.raises(InvalidCaseAction):
                current.refresh_assessment(closed)
    assert events(current, case.id) == history


def write_legacy_notebook(path: Path, last_event: str) -> DiagnosticCase:
    """An old database can contain yesterday's accepted proposal beside newer evidence."""
    start = datetime(2026, 1, 1, tzinfo=UTC)
    case = DiagnosticCase(
        title="Practice case",
        complaint="External display is blank",
        created_at=start,
        updated_at=start,
    )
    case.assessment = MockDiagnosticModel().assess(case, [])
    case.assessment.generated_at = start + timedelta(seconds=1)
    audit = [
        ("case.created", {"complaint": case.complaint}),
        (
            "assessment.accepted",
            {"model": "mock", "assessment": case.assessment.model_dump(mode="json")},
        ),
    ]
    if last_event != "assessment.accepted":
        observation = Observation(
            text="The monitor menu opens", created_at=start + timedelta(seconds=2)
        )
        case.observations.append(observation)
        audit.append(("observation.recorded", observation.model_dump(mode="json")))
    if last_event == "assessment.rejected":
        case.last_error = "Local reasoning failed; recorded data is safe: TimeoutError"
        audit.append(("assessment.rejected", {"model": "mock", "error": case.last_error}))
    case.updated_at = start + timedelta(seconds=len(audit) - 1)
    legacy_fields = {
        "id", "title", "complaint", "device", "status", "observations", "completed_tests",
        "assessment", "last_error", "created_at", "updated_at",
    }
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE cases (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
                state_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE case_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL
                REFERENCES cases(id) ON DELETE CASCADE, event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL, created_at TEXT NOT NULL
            );
        """)
        db.execute(
            "INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
            (
                case.id, case.title, case.status.value, case.model_dump_json(include=legacy_fields),
                case.created_at.isoformat(), case.updated_at.isoformat(),
            ),
        )
        db.executemany(
            "INSERT INTO case_events(case_id, event_type, payload_json, created_at) "
            "VALUES (?, ?, ?, ?)",
            [
                (case.id, kind, json.dumps(payload), (start + timedelta(seconds=i)).isoformat())
                for i, (kind, payload) in enumerate(audit)
            ],
        )
    return case


@pytest.mark.parametrize(
    "last_event", ["assessment.accepted", "observation.recorded", "assessment.rejected"]
)
def test_legacy_notebook_only_exposes_current_actions(tmp_path: Path, last_event: str) -> None:
    path = tmp_path / "notebook.db"
    original = write_legacy_notebook(path, last_event)
    current = open_notebook(path)
    case = current.get_case(original.id)

    assert current.list_cases()[0] == case
    assert case.observations == original.observations
    assert "assessment.accepted" in events(current, case.id)
    if last_event == "assessment.accepted":
        assert case.assessment_status == "accepted"
        assert case.assessment == original.assessment
        return

    if last_event == "observation.recorded":
        assert case.assessment_status == "pending" and case.assessment is None
    else:
        assert case.assessment_status == "failed" and case.last_error
        assert case.assessment.next_test is None and case.assessment.intervention is None
    with pytest.raises(InvalidCaseAction):
        current.complete_test(case.id, original.assessment.next_test.id, "Stale completion")
    assert "The monitor menu opens" in current.export_markdown(case.id)
