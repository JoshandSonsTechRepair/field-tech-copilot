from __future__ import annotations

from datetime import datetime

from fieldtech.core.database import CaseChanged, Database
from fieldtech.core.guards import GuardrailViolation, validate_assessment
from fieldtech.core.models import (
    CaseStatus,
    Citation,
    CompletedTest,
    DeviceContext,
    DiagnosticCase,
    Observation,
    new_id,
    requests_inspection_only,
    utc_now,
)
from fieldtech.knowledge.store import KnowledgeSnippet, KnowledgeStore
from fieldtech.providers.base import DiagnosticModel


class CaseNotFound(LookupError):
    pass


class InvalidCaseAction(ValueError):
    pass


class DiagnosticService:
    def __init__(
        self,
        database: Database,
        knowledge: KnowledgeStore,
        model: DiagnosticModel,
    ):
        self.database = database
        self.knowledge = knowledge
        self.model = model

    def create_case(
        self,
        complaint: str,
        title: str | None = None,
        device: DeviceContext | None = None,
        inspection_only: bool = False,
    ) -> DiagnosticCase:
        clean_complaint = complaint.strip()
        case = DiagnosticCase(
            title=(title or clean_complaint[:80]).strip(),
            complaint=clean_complaint,
            device=device or DeviceContext(),
            inspection_only=inspection_only or requests_inspection_only(clean_complaint),
        )
        return self._assess_after(
            case,
            event_type="case.created",
            event_payload={"complaint": clean_complaint, "device": case.device.model_dump()},
        )

    def list_cases(self) -> list[DiagnosticCase]:
        return self.database.list_cases()

    def get_case(self, case_id: str) -> DiagnosticCase:
        case = self.database.get_case(case_id)
        if case is None:
            raise CaseNotFound(case_id)
        return case

    def add_observation(
        self, case_id: str, text: str, source: str = "technician"
    ) -> DiagnosticCase:
        case = self.get_case(case_id)
        self._require_active(case)
        observation = Observation(text=text.strip(), source=source)
        case.observations.append(observation)
        if requests_inspection_only(observation.text):
            case.inspection_only = True
        return self._assess_after(
            case,
            event_type="observation.recorded",
            event_payload=observation.model_dump(mode="json"),
        )

    def complete_test(
        self,
        case_id: str,
        test_id: str,
        result: str,
        outcome: str = "other",
        confirmed: bool = False,
    ) -> DiagnosticCase:
        case = self.get_case(case_id)
        self._require_active(case)
        proposal = case.assessment.next_test if case.assessment else None
        if proposal is None or proposal.id != test_id:
            raise InvalidCaseAction("That test is no longer the current proposed test")
        if proposal.requires_confirmation and not confirmed:
            raise InvalidCaseAction("This test requires explicit technician confirmation")
        completed = CompletedTest(proposal=proposal, result=result.strip(), outcome=outcome)
        case.completed_tests.append(completed)
        if requests_inspection_only(completed.result):
            case.inspection_only = True
        return self._assess_after(
            case,
            event_type="test.completed",
            event_payload=completed.model_dump(mode="json"),
        )

    def close_case(self, case_id: str) -> DiagnosticCase:
        case = self.get_case(case_id)
        case.status = CaseStatus.CLOSED
        return self._save_current(case, "case.closed")

    def delete_case(self, case_id: str) -> bool:
        if not self.database.delete_case(case_id):
            raise CaseNotFound(case_id)
        return True

    def refresh_assessment(self, case: DiagnosticCase) -> DiagnosticCase:
        self._require_active(case)
        return self._assess_after(case, "assessment.requested")

    def set_inspection_mode(
        self, case_id: str, inspection_only: bool, expected_updated_at: datetime
    ) -> DiagnosticCase:
        case = self.get_case(case_id)
        self._require_active(case)
        if expected_updated_at != case.updated_at:
            raise InvalidCaseAction("The case changed. Reload it before changing its mode.")
        if case.inspection_only == inspection_only:
            return case
        case.inspection_only = inspection_only
        return self._assess_after(
            case, "inspection_mode.changed", {"inspection_only": inspection_only},
        )

    def _save_current(
        self,
        case: DiagnosticCase,
        event_type: str,
        event_payload: dict[str, object] | None = None,
    ) -> DiagnosticCase:
        try:
            return self.database.save_case(
                case, event_type, event_payload, expected_updated_at=case.updated_at,
            )
        except CaseChanged as exc:
            self.get_case(case.id)  # A deleted case gets its normal 404.
            raise InvalidCaseAction("The case changed. Reload it before trying again.") from exc

    def _assess_after(
        self,
        case: DiagnosticCase,
        event_type: str,
        event_payload: dict[str, object] | None = None,
    ) -> DiagnosticCase:
        previous = case.assessment if case.assessment_status == "accepted" else None
        if case.inspection_only:
            case.set_inspection_guidance()
            event_payload = {
                **(event_payload or {}),
                "inspection_only": True,
                "guidance_source": "notebook",
                "question": case.assessment.clarifying_questions[0],
            }
        else:
            case.await_assessment()
        if event_type == "case.created":
            saved = self.database.save_case(case, event_type, event_payload)
        else:
            saved = self._save_current(case, event_type, event_payload)
        if saved.inspection_only:
            return saved

        # No old proposal is actionable from this point, including during a restart.
        # Keep historical reasoning available to the provider on a separate object.
        try:
            context = saved.model_copy(deep=True)
            context.assessment = previous
            if previous is None and event_type not in {"case.created", "inspection_mode.changed"}:
                context.assessment = self.database.previous_assessment(saved.id)
            snippets = self.knowledge.search(self._retrieval_query(context))
            assessment = self.model.assess(context, snippets).model_copy(deep=True)
            self._hydrate_citations(assessment, snippets)
            validate_assessment(saved, assessment)
            # Only this accepted revision can authorize completion of its proposed test.
            assessment.generated_at = utc_now()
            if assessment.next_test is not None:
                assessment.next_test.id = new_id("test")
        except Exception as exc:
            saved.reject_assessment(self._safe_error(exc))
            result_event = "assessment.rejected"
            result_payload = {"model": self.model.name, "error": saved.last_error}
        else:
            saved.assessment = assessment
            saved.assessment_status = "accepted"
            result_event = "assessment.accepted"
            result_payload = {
                "model": self.model.name,
                "assessment": assessment.model_dump(mode="json"),
            }

        try:
            return self.database.save_case(
                saved, result_event, result_payload, expected_updated_at=saved.updated_at,
            )
        except CaseChanged:
            # A newer assessment, evidence edit, closure or deletion wins. Never
            # record this obsolete attempt as having accepted or rejected their data.
            return self.get_case(saved.id)

    def export_markdown(self, case_id: str) -> str:
        case = self.get_case(case_id)
        lines = [
            f"# {case.title}",
            "",
            f"- Case ID: `{case.id}`",
            f"- Status: {case.status.value}",
            f"- Created: {case.created_at.isoformat()}",
            f"- Updated: {case.updated_at.isoformat()}",
            "",
            "## Complaint",
            "",
            case.complaint,
            "",
            "## Device",
            "",
            f"- Manufacturer: {case.device.manufacturer or 'Not recorded'}",
            f"- Model: {case.device.model or 'Not recorded'}",
            f"- Operating system: {case.device.operating_system or 'Not recorded'}",
            f"- Notes: {case.device.notes or 'None'}",
            "",
            "## Observations",
            "",
        ]
        lines.extend(
            f"- {item.created_at.isoformat()} — {item.source}: {item.text}"
            for item in case.observations
        )
        if not case.observations:
            lines.append("- None recorded")

        lines.extend(["", "## Completed tests", ""])
        for item in case.completed_tests:
            lines.extend(
                [
                    f"### {item.proposal.title}",
                    "",
                    f"- Key: `{item.proposal.key}`",
                    f"- Outcome: {item.outcome}",
                    f"- Result: {item.result}",
                    f"- Completed: {item.completed_at.isoformat()}",
                    "",
                ]
            )
        if not case.completed_tests:
            lines.append("- None recorded")

        if case.assessment_status == "inspection" and case.assessment:
            lines.extend([
                "", "## Notebook observation guidance", "", case.assessment.summary,
                "", case.assessment.clarifying_questions[0], "", case.assessment.technician_message,
            ])
        elif case.assessment_status != "accepted":
            detail = (
                "A current assessment is unavailable. Reassess the saved evidence."
                if case.assessment_status == "pending"
                else "The latest assessment failed. Reassess the saved evidence."
            )
            lines.extend(["", "## Assessment status", "", detail])
        elif case.assessment:
            lines.extend(["", "## Latest assessment", "", case.assessment.summary, ""])
            lines.append("### Hypotheses")
            lines.append("")
            for item in case.assessment.hypotheses:
                lines.append(
                    f"- **{item.label}** — {item.status.value}, confidence {item.confidence.value}"
                )
            if case.assessment.intervention:
                lines.extend(
                    [
                        "",
                        "### Proposed intervention",
                        "",
                        f"**{case.assessment.intervention.title}:** "
                        f"{case.assessment.intervention.rationale}",
                    ]
                )
            lines.extend(["", "### Sources", ""])
            lines.extend(
                f"- {item.title} — {item.source_title}"
                for item in case.assessment.citations
            )
            if not case.assessment.citations:
                lines.append("- No local sources cited")

        lines.extend(
            [
                "",
                "---",
                "Generated by Field Tech Copilot. Technician decision support only; "
                "verify all work.",
                "",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _require_active(case: DiagnosticCase) -> None:
        if case.status != CaseStatus.ACTIVE:
            raise InvalidCaseAction("The case is closed")

    @staticmethod
    def _retrieval_query(case: DiagnosticCase) -> str:
        parts = [case.complaint]
        parts.extend(item.text for item in case.observations[-3:])
        if case.assessment:
            parts.extend(item.label for item in case.assessment.hypotheses[:5])
        return " ".join(parts)

    @staticmethod
    def _hydrate_citations(assessment: object, snippets: list[KnowledgeSnippet]) -> None:
        requested = set(assessment.cited_card_ids)
        if assessment.next_test:
            requested.update(assessment.next_test.cited_card_ids)
        if assessment.intervention:
            requested.update(assessment.intervention.cited_card_ids)
        allowed = {item.card_id: item for item in snippets}
        assessment.cited_card_ids = [card_id for card_id in requested if card_id in allowed]
        assessment.citations = [
            Citation(
                card_id=item.card_id,
                title=item.title,
                source_title=item.source_title,
                source_url=item.source_url,
                section=item.section,
                verified_at=item.verified_at,
            )
            for card_id in assessment.cited_card_ids
            if (item := allowed.get(card_id)) is not None
        ]

    @staticmethod
    def _safe_error(exc: Exception) -> str:
        if isinstance(exc, GuardrailViolation):
            if str(exc).startswith("Model proposed completed test "):
                return "The proposed test repeated completed work without a supported change."
            return f"Guardrail rejected the model response: {exc}"
        # Provider error bodies and validation failures can contain model output.
        return f"The latest assessment failed ({type(exc).__name__}). The evidence is saved."
