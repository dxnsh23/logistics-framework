"""
Step 6 — Produce the evidence-based assessment.

Combines the cause result (Step 4) and the custody result (Step 5) into one
of four confidence levels: High, Moderate, Low, or Unresolved. Custody
overlap is never, by itself, treated as proof of responsibility.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .causes import CauseResult, CauseOutcome
from .custody import CustodyMappingResult
from .localization import LocalizationResult


class Confidence(Enum):
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    UNRESOLVED = "unresolved"


@dataclass
class AssessmentReport:
    confidence: Confidence
    named_cause: Optional[str]
    named_party: Optional[str]
    supporting_evidence_summary: str
    conflicting_evidence_summary: str


def assess(loc: LocalizationResult, cause: CauseResult, custody: CustodyMappingResult) -> AssessmentReport:
    if loc.conflicting or loc.flagged:
        return AssessmentReport(
            confidence=Confidence.LOW,
            named_cause=None, named_party=None,
            supporting_evidence_summary="Damage interval could not be refined beyond the initial bound.",
            conflicting_evidence_summary="Checkpoint or window evidence conflicted; original interval retained.",
        )

    if cause.outcome == CauseOutcome.INSUFFICIENT:
        return AssessmentReport(
            confidence=Confidence.UNRESOLVED,
            named_cause=None, named_party=None,
            supporting_evidence_summary="No cause reached the minimum support threshold.",
            conflicting_evidence_summary="Insufficient or non-informative evidence for all candidate causes.",
        )

    if cause.outcome == CauseOutcome.UNRESOLVED:
        return AssessmentReport(
            confidence=Confidence.UNRESOLVED,
            named_cause=None, named_party=None,
            supporting_evidence_summary=f"Plausible causes: {[c.value for c in cause.plausible_causes]}",
            conflicting_evidence_summary="Two or more causes cleared the support threshold without a clear margin.",
        )

    # cause.outcome == LEADING from here on.
    if custody.crosses_handover:
        return AssessmentReport(
            confidence=Confidence.MODERATE,
            named_cause=cause.leading_cause.value,
            named_party=None,
            supporting_evidence_summary=f"Leading cause: {cause.leading_cause.value} (score "
                                         f"{cause.scores[cause.leading_cause]:.2f}).",
            conflicting_evidence_summary=f"Refined interval crosses a custody handover between "
                                          f"{[s.party for s in custody.candidate_stages]}.",
        )

    if not custody.candidate_stages:
        return AssessmentReport(
            confidence=Confidence.LOW,
            named_cause=cause.leading_cause.value,
            named_party=None,
            supporting_evidence_summary=f"Leading cause: {cause.leading_cause.value}.",
            conflicting_evidence_summary="No custody record overlaps the refined interval.",
        )

    party = custody.candidate_stages[0].party
    top_score = cause.scores[cause.leading_cause]
    runner_up_score = cause.scores.get(cause.runner_up, -1.0) if cause.runner_up else -1.0
    strong = top_score >= 0.75 and (top_score - runner_up_score) >= 0.4

    return AssessmentReport(
        confidence=Confidence.HIGH if strong else Confidence.MODERATE,
        named_cause=cause.leading_cause.value,
        named_party=party,
        supporting_evidence_summary=f"Leading cause: {cause.leading_cause.value} (score {top_score:.2f}), "
                                     f"custody: {party}.",
        conflicting_evidence_summary="" if strong else "Alternative cause(s) remain plausible at lower support.",
    )
