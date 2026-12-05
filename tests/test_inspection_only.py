import json
import re
import sqlite3
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from fieldtech.api.app import create_app
from fieldtech.config import Settings
from fieldtech.knowledge.store import KnowledgeStore
from fieldtech.providers.mock import MockDiagnosticModel


def open_client(path: Path) -> TestClient:
    client = TestClient(create_app(Settings(data_dir=path)), base_url="http://localhost")
    token = re.search(r'name="fieldtech-token" content="([^"]+)"', client.get("/").text)
    assert token
    client.headers.update({"X-Fieldtech-Token": token[1]})
    return client


@pytest.fixture
def reasoning(monkeypatch: pytest.MonkeyPatch) -> tuple[Mock, Mock]:
    model = Mock(wraps=MockDiagnosticModel())
    model.name = "counted-test-model"
    lookup = Mock(return_value=[])
    monkeypatch.setattr("fieldtech.api.app.build_provider", lambda settings: model)
    monkeypatch.setattr(KnowledgeStore, "search", lookup)
    return model.assess, lookup


def inspection_question(case: dict) -> str:
    assert case["inspection_only"] is True
    assert case["assessment_status"] == "inspection"
    assert case["last_error"] is None
    assessment = case["assessment"]
    assert assessment["next_test"] is None and assessment["intervention"] is None
    assert assessment["hypotheses"] == [] and assessment["citations"] == []
    question, = assessment["clarifying_questions"]
    assert question.strip().endswith("?")
    return question


@pytest.mark.parametrize(
    ("complaint", "restricted"),
    [
        ("Please don’t make any changes. The screen is black.", True),
        ("I just want to look. The printer is paused.", True),
        ("The screen is black. I did not make any changes.", False),
    ],
)
def test_explicit_limits_are_distinct_from_case_history(
    tmp_path: Path, reasoning: tuple[Mock, Mock], complaint: str, restricted: bool
) -> None:
    assess, _ = reasoning
    response = open_client(tmp_path).post("/api/cases", json={"complaint": complaint})
    assert response.status_code == 201
    assert response.json()["inspection_only"] is restricted
    assert assess.call_count == (0 if restricted else 1)


def replace_snapshot(path: Path, case_id: str, changes: dict) -> None:
    """Write the pre-feature state shape without calling a current product mutation."""
    with sqlite3.connect(Settings(data_dir=path).database_path) as db:
        row = db.execute("SELECT state_json FROM cases WHERE id = ?", (case_id,)).fetchone()
        state = json.loads(row[0])
        state.pop("inspection_only")
        state.update(changes)
        db.execute(
            "UPDATE cases SET state_json = ? WHERE id = ?", (json.dumps(state), case_id)
        )


@pytest.mark.parametrize(
    ("complaint", "options"),
    [
        ("The printer is paused.", {"inspection_only": True}),
        ("I want to inspect the queue without clearing it or changing any settings.", {}),
    ],
    ids=["checked-at-intake", "plain-language-queue"],
)
def test_inspection_persists_and_needs_fresh_authorization_to_resume(
    tmp_path: Path, reasoning: tuple[Mock, Mock], complaint: str, options: dict
) -> None:
    assess, lookup = reasoning
    client = open_client(tmp_path)
    created = client.post("/api/cases", json={"complaint": complaint, **options})
    assert created.status_code == 201
    case = created.json()
    question = inspection_question(case)
    if not options:
        assert "queue" in question.lower() and "status" in question.lower()
    path = "/api/cases/" + case["id"]
    original_timestamp = case["updated_at"]

    client = open_client(tmp_path)
    assert client.get(path).json() == case
    inspected = client.post(path + "/observations", json={"text": "The first job shows Paused."})
    assert inspected.status_code == 200
    inspection_question(inspected.json())
    refreshed = client.post(path + "/refresh")
    assert refreshed.status_code == 200
    inspection_question(refreshed.json())
    assert client.post(
        path + "/inspection-mode",
        json={"inspection_only": False, "expected_updated_at": original_timestamp},
    ).status_code == 409
    assert client.get(path).json()["inspection_only"] is True
    assess.assert_not_called()
    lookup.assert_not_called()

    resumed = client.post(
        path + "/inspection-mode",
        json={"inspection_only": False, "expected_updated_at": refreshed.json()["updated_at"]},
    )
    assert resumed.status_code == 200
    assert resumed.json()["inspection_only"] is False
    assert resumed.json()["assessment_status"] == "accepted"
    assert resumed.json()["assessment"]["next_test"] is not None
    assess.assert_called_once()
    lookup.assert_called_once()
    reopened = open_client(tmp_path)
    followup = reopened.post(path + "/observations", json={"text": "Two pages have printed."})
    assert followup.status_code == 200 and followup.json()["inspection_only"] is False
    assert assess.call_count == lookup.call_count == 2


def test_observation_replaces_existing_monitor_advice_before_reasoning(
    tmp_path: Path, reasoning: tuple[Mock, Mock]
) -> None:
    assess, lookup = reasoning
    client = open_client(tmp_path)
    created = client.post("/api/cases", json={
        "complaint": "The monitor says No Signal. Its menu opens and the cable is in HDMI 2.",
    })
    assert created.status_code == 201
    previous = created.json()["assessment"]
    path = "/api/cases/" + created.json()["id"]
    assess.assert_called_once()
    lookup.assert_called_once()

    request = (
        "I can inspect the menu, but I do not want to change any settings yet. "
        "What should I look at first?"
    )
    response = client.post(path + "/observations", json={"text": request})
    assert response.status_code == 200
    case = response.json()
    question = inspection_question(case)
    assert "input" in question.lower()
    assert case["observations"][-1]["text"] == request
    assert client.get("/api/cases").json() == [case]
    assert client.post(
        path + "/tests/" + previous["next_test"]["id"] + "/complete",
        json={"result": "Attempt to complete the superseded test"},
    ).status_code == 409
    exported = client.get(path + "/export").text
    assert request in exported and question in exported
    assert "notebook" in exported.lower()
    assert previous["summary"] not in exported
    assert previous["hypotheses"][0]["label"] not in exported
    assert previous["next_test"]["title"] not in exported
    assess.assert_called_once()
    lookup.assert_called_once()


def test_unrestricted_legacy_case_does_not_imply_an_inspection_request(
    tmp_path: Path, reasoning: tuple[Mock, Mock]
) -> None:
    assess, lookup = reasoning
    client = open_client(tmp_path)
    response = client.post("/api/cases", json={
        "complaint": "Our training laptop lost its connection. No settings were changed.",
    })
    assert response.status_code == 201
    original = response.json()
    assert original["inspection_only"] is False and original["assessment_status"] == "accepted"

    # Older case snapshots lack the mode flag. Reopening one must preserve its validated state.
    replace_snapshot(tmp_path, original["id"], {})
    reopened = open_client(tmp_path).get("/api/cases/" + original["id"]).json()
    assert reopened["inspection_only"] is False
    assert reopened["assessment"] == original["assessment"]
    assess.assert_called_once()
    lookup.assert_called_once()


def test_reopening_legacy_inspection_note_withholds_old_action(
    tmp_path: Path, reasoning: tuple[Mock, Mock]
) -> None:
    assess, lookup = reasoning
    client = open_client(tmp_path)
    case = client.post("/api/cases", json={"complaint": "A print job is stuck."}).json()
    path = "/api/cases/" + case["id"]
    normal = client.post(path + "/observations", json={"text": "The print queue is open."})
    assert normal.status_code == 200
    old = normal.json()
    note = "I want to inspect the queue without clearing it or changing any settings."
    old["observations"][-1]["text"] = note
    replace_snapshot(tmp_path, case["id"], {"observations": old["observations"]})
    assess.reset_mock()
    lookup.reset_mock()

    reopened = open_client(tmp_path)
    inspection_question(reopened.get(path).json())
    assert reopened.post(
        path + "/tests/" + old["assessment"]["next_test"]["id"] + "/complete",
        json={"result": "Submission from an old open tab"},
    ).status_code == 409
    assert note in reopened.get(path + "/export").text
    assess.assert_not_called()
    lookup.assert_not_called()
