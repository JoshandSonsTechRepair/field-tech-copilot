from __future__ import annotations

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def action_fingerprint(value: str) -> str:
    """Create a stable, human-auditable duplicate-test key."""
    return "-".join(re.findall(r"[a-z0-9]+", value.lower())).strip("-")


# Match explicit limits on the work, rather than inferring permission from a
# symptom such as "the drive is read-only" or a history such as "nothing changed".
_INSPECTION_REQUEST = re.compile(
    r"\b(?:do not|don't)\s+(?:(?:want|wish)\s+(?:you\s+)?to\s+)?"
    r"(?:(?:change|adjust|modify|reset)\s+(?:(?:any|the|my|our|device|system)\s+)*"
    r"(?:settings?|configuration|anything)"
    r"|(?:make|apply)\s+(?:(?:any|further|settings?)\s+)*(?:changes?|adjustments?))\b"
    r"|\bwithout\s+(?:[^.!?;,\n]{1,55}\s+(?:or|and)\s+)?"
    r"(?:changing|adjusting|modifying)\s+(?:(?:any|the)\s+)*"
    r"(?:settings?|configuration|anything)\b"
    r"|\bwithout\s+(?:clearing|cancelling|canceling|purging)\s+(?:(?:the|any)\s+)?"
    r"(?:print(?:er)?\s+)?(?:queue|jobs?)\b"
    r"|(?:^|[.!?;:,]\s*|\bplease\s+)(?:no\s+(?:settings?\s+)?changes"
    r"(?:\s+(?:to\s+(?:the\s+)?settings|yet|please|for now))*"
    r"|(?:look|inspect|observe|inspection|observation)[ -]only(?:\s+for now)?)"
    r"(?=\s*(?:$|[.!?;:,]))"
    r"|\b(?:only\s+(?:(?:want|have permission|have approval|am authorized|allowed)\s+to\s+)?"
    r"|(?:please|let's)\s+(?:just|only)\s+)(?:inspect|observe|look)(?!\s+(?:like|for))\b"
    r"|\b(?:inspection|observation)[ -]only\s+(?:mode|guidance|checks?)\b"
    r"|\b(?:i|we)\s+just\s+want\s+to\s+(?:inspect|observe|look)(?!\s+like)\b"
    r"|\b(?:want|request|authorize|permit)\s+(?:an?\s+)?(?:inspection|observation)[ -]only\b"
    r"|\b(?:inspection|observation|read)[ -]only\s+(?:please|for now)\b",
    re.IGNORECASE,
)

_QUEUE = re.compile(r"\b(?:queue|print jobs?|print(?:er)? spooler)\b", re.I)
_PRINT = re.compile(r"\bprint(?:er|ing|s)?\b", re.I)
_MONITOR = re.compile(r"\b(?:monitors?|hdmi|displayport|no signal)\b", re.I)
_INPUT_LABEL = r"(?:HDMI|DP|DisplayPort|VGA|DVI|USB-C)(?:[ -]?\d+)?"
_RECORDED_INPUT = re.compile(
    rf"^\s*{_INPUT_LABEL}\s*[.!]?\s*$"
    rf"|\b(?:selected|input|source|displayed|shows|reads)\b[^.!?]{{0,40}}\b{_INPUT_LABEL}\b",
    re.I,
)
_STATUS_LABEL = r"(?:paused|printing|pending|spooling|error|offline|held|queued|waiting|deleting)"
_RECORDED_JOB_STATUS = re.compile(
    rf"^\s*{_STATUS_LABEL}\s*[.!]?\s*$"
    rf"|\b(?:job|status|shows|reads|says|listed as)\b[^.!?]{{0,30}}\b{_STATUS_LABEL}\b",
    re.I,
)


def requests_inspection_only(text: str) -> bool:
    return bool(_INSPECTION_REQUEST.search(text.replace("’", "'")))


class RiskLevel(StrEnum):
    SAFE = "safe"
    CAUTION = "caution"
    DESTRUCTIVE = "destructive"


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class HypothesisStatus(StrEnum):
    CANDIDATE = "candidate"
    ACTIVE = "active"
    SUPPORTED = "supported"
    WEAKENED = "weakened"
    ELIMINATED = "eliminated"
    CONFIRMED = "confirmed"


class Disposition(StrEnum):
    ACTIVE = "active"
    NEEDS_INFORMATION = "needs_information"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    READY_TO_INTERVENE = "ready_to_intervene"
    ESCALATE = "escalate"


class CaseStatus(StrEnum):
    ACTIVE = "active"
    CLOSED = "closed"


class DeviceContext(BaseModel):
    manufacturer: str | None = None
    model: str | None = None
    operating_system: str | None = None
    notes: str | None = None


class Observation(BaseModel):
    id: str = Field(default_factory=lambda: new_id("obs"))
    text: str = Field(min_length=1, max_length=8_000)
    source: Literal["customer", "technician", "system"] = "technician"
    created_at: datetime = Field(default_factory=utc_now)


class Hypothesis(BaseModel):
    id: str = Field(default_factory=lambda: new_id("hyp"))
    label: str = Field(min_length=1, max_length=500)
    status: HypothesisStatus = HypothesisStatus.ACTIVE
    confidence: Confidence = Confidence.LOW
    evidence_for: list[str] = Field(default_factory=list, max_length=20)
    evidence_against: list[str] = Field(default_factory=list, max_length=20)


class TestProposal(BaseModel):
    id: str = Field(default_factory=lambda: new_id("test"))
    key: str = Field(
        min_length=1,
        max_length=200,
        description="Stable action-target key, for example ping-default-gateway",
    )
    title: str = Field(min_length=1, max_length=500)
    rationale: str = Field(min_length=1, max_length=2_000)
    instructions: list[str] = Field(min_length=1, max_length=20)
    expected_results: list[str] = Field(default_factory=list, max_length=20)
    risk: RiskLevel = RiskLevel.SAFE
    prerequisites: list[str] = Field(default_factory=list, max_length=20)
    rollback: str | None = Field(default=None, max_length=2_000)
    requires_confirmation: bool = False
    repeat_reason: str | None = Field(default=None, max_length=1_000)
    cited_card_ids: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_risk_controls(self) -> TestProposal:
        self.key = action_fingerprint(self.key or self.title)
        if self.risk == RiskLevel.DESTRUCTIVE:
            if not self.requires_confirmation:
                raise ValueError("destructive tests must require confirmation")
            if not self.prerequisites:
                raise ValueError("destructive tests must state prerequisites")
            if not self.rollback:
                raise ValueError("destructive tests must state rollback or lack of rollback")
        return self


class CompletedTest(BaseModel):
    proposal: TestProposal
    result: str = Field(min_length=1, max_length=8_000)
    outcome: Literal["pass", "fail", "inconclusive", "blocked", "other"] = "other"
    completed_at: datetime = Field(default_factory=utc_now)


class Intervention(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    rationale: str = Field(min_length=1, max_length=2_000)
    steps: list[str] = Field(min_length=1, max_length=30)
    verification: list[str] = Field(min_length=1, max_length=20)
    risk: RiskLevel = RiskLevel.CAUTION
    prerequisites: list[str] = Field(default_factory=list, max_length=20)
    rollback: str | None = Field(default=None, max_length=2_000)
    requires_confirmation: bool = False
    cited_card_ids: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_risk_controls(self) -> Intervention:
        if self.risk == RiskLevel.DESTRUCTIVE:
            if not self.requires_confirmation:
                raise ValueError("destructive interventions must require confirmation")
            if not self.prerequisites:
                raise ValueError("destructive interventions must state prerequisites")
            if not self.rollback:
                raise ValueError(
                    "destructive interventions must state rollback or explicitly state none"
                )
        return self


class Citation(BaseModel):
    card_id: str
    title: str
    source_title: str
    source_url: str | None = None
    section: str | None = None
    verified_at: str | None = None


class Assessment(BaseModel):
    summary: str = Field(min_length=1, max_length=4_000)
    technician_message: str = Field(min_length=1, max_length=4_000)
    disposition: Disposition = Disposition.ACTIVE
    hypotheses: list[Hypothesis] = Field(default_factory=list, max_length=12)
    next_test: TestProposal | None = None
    intervention: Intervention | None = None
    clarifying_questions: list[str] = Field(default_factory=list, max_length=5)
    uncertainties: list[str] = Field(default_factory=list, max_length=12)
    cited_card_ids: list[str] = Field(default_factory=list, max_length=12)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    generated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_disposition(self) -> Assessment:
        if self.disposition == Disposition.READY_TO_INTERVENE and self.intervention is None:
            raise ValueError("ready_to_intervene requires an intervention")
        if self.next_test is not None and self.intervention is not None:
            raise ValueError("return a next test or an intervention, not both")
        return self


class DiagnosticCase(BaseModel):
    id: str = Field(default_factory=lambda: new_id("case"))
    title: str = Field(min_length=1, max_length=300)
    complaint: str = Field(min_length=1, max_length=8_000)
    device: DeviceContext = Field(default_factory=DeviceContext)
    status: CaseStatus = CaseStatus.ACTIVE
    observations: list[Observation] = Field(default_factory=list)
    completed_tests: list[CompletedTest] = Field(default_factory=list)
    assessment: Assessment | None = None
    assessment_status: Literal["pending", "accepted", "failed", "inspection"] = "pending"
    inspection_only: bool = False
    last_error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def protect_legacy_inspection_requests(self) -> DiagnosticCase:
        if "inspection_only" not in self.model_fields_set and (
            requests_inspection_only(self.complaint)
            or any(requests_inspection_only(note.text) for note in self.observations)
        ):
            self.inspection_only = True
            self.set_inspection_guidance()
        return self

    @property
    def completed_test_keys(self) -> set[str]:
        return {item.proposal.key for item in self.completed_tests}

    def await_assessment(self) -> None:
        self.assessment_status = "pending"
        self.assessment = None
        self.last_error = None

    def set_inspection_guidance(self) -> None:
        # The latest relevant technician/customer description determines the
        # subject. Never echo arbitrary model output into a read-only question.
        question = "What exact message, label, or status is currently visible?"
        notes = [note.text for note in reversed(self.observations)]
        for text in [*notes, self.complaint, self.title]:
            if _QUEUE.search(text):
                if _PRINT.search(text):
                    question = "What status is shown beside the affected job in the print queue?"
                else:
                    question = "What status is visible beside the affected entry in the queue?"
                if any(_RECORDED_JOB_STATUS.search(note) for note in notes):
                    question = "What other message is visible beside that entry in the queue?"
                break
            if _MONITOR.search(text):
                question = "Which input label is currently displayed in the monitor's source menu?"
                if any(_RECORDED_INPUT.search(note) for note in notes):
                    question = "With the input label recorded, what message is visible on screen?"
                break
        self.assessment_status = "inspection"
        self.last_error = None
        self.assessment = Assessment(
            summary="Inspection only. The notebook is asking for a visible observation.",
            technician_message="Record what you can see. If the detail is not visible, say so.",
            disposition=Disposition.NEEDS_INFORMATION,
            clarifying_questions=[question],
            generated_at=self.updated_at,
        )

    def reject_assessment(self, error: str) -> None:
        self.assessment_status = "failed"
        self.last_error = error
        self.assessment = Assessment(
            summary="Your evidence is saved. The latest assessment was not accepted.",
            technician_message="Review the recorded evidence and reassess before acting.",
            disposition=Disposition.ESCALATE,
            generated_at=self.updated_at,
        )
