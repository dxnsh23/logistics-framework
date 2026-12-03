"""
Step 4 — Competing-Cause Evaluation.

S_c = sum(Q_i * s_ic) / sum(Q_i)   over credible items

Decision rules (a)-(d) exactly as specified in the report:
  (a) No credible evidence, or every s_ic == 0  -> "Insufficient Evidence".
  (b) A cause only counts if S_c >= tau.
  (c) Leading cause: exactly one cause clears tau, OR top beats runner-up by >= margin m.
  (d) Otherwise (two+ causes clear tau, gap < m, including ties) -> "Unresolved", all reported.

The support-value rule table (Step 4, "How support values are assigned") is
fixed BEFORE calibration/testing and never changed afterward. It is kept in
`SUPPORT_TABLE` below, one function per evidence type, each returning a dict
{Cause: s_ic} using only the evidence item's payload — never hand-tuned per case.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .models import EvidenceItem, EvidenceType, Cause


class CauseOutcome(Enum):
    LEADING = "leading_cause"
    UNRESOLVED = "unresolved_competing_causes"
    INSUFFICIENT = "insufficient_evidence"


@dataclass
class CauseResult:
    outcome: CauseOutcome
    scores: dict               # {Cause: S_c} for every cause that was scored
    leading_cause: Optional[Cause] = None
    runner_up: Optional[Cause] = None
    plausible_causes: list = None  # populated when UNRESOLVED


# ---------------------------------------------------------------------------
# Fixed support-value rule table. +1 strongly supports, +0.5 weakly supports,
# 0 no bearing, -0.5 weakly argues against, -1 strongly argues against.
# This table is calibrated once and frozen before test scenarios are run.
# ---------------------------------------------------------------------------

def _support_sensor_anomaly(item: EvidenceItem) -> dict:
    kind = item.payload.get("anomaly_kind", "shock")
    magnitude = item.payload.get("magnitude", 0.0)   # normalized 0-1, 1 = severe
    s = {c: 0.0 for c in Cause}
    if kind == "shock":
        s[Cause.HANDLING_IMPACT] = 1.0 if magnitude >= 0.7 else 0.5
        s[Cause.SECURING_FAILURE] = 0.5 if magnitude >= 0.7 else 0.0
    elif kind == "temperature":
        s[Cause.TEMPERATURE_EXCURSION] = 1.0 if magnitude >= 0.7 else 0.5
    elif kind == "vibration_sustained":
        s[Cause.SECURING_FAILURE] = 1.0 if magnitude >= 0.6 else 0.5
    return s


def _support_photograph(item: EvidenceItem) -> dict:
    condition = item.payload.get("condition", "unknown")  # intact / crushed / wet / loose_in_box
    s = {c: 0.0 for c in Cause}
    if condition == "intact":
        # A photo showing intact cargo argues weakly against any active-at-that-time cause.
        for c in Cause:
            s[c] = -0.5
    elif condition == "crushed":
        s[Cause.HANDLING_IMPACT] = 1.0
        s[Cause.PACKAGING_FAILURE] = 0.5
    elif condition == "wet":
        s[Cause.TEMPERATURE_EXCURSION] = 0.5
    elif condition == "loose_in_box":
        s[Cause.PACKAGING_FAILURE] = 1.0
        s[Cause.SECURING_FAILURE] = 0.5
    return s


def _support_inspection_note(item: EvidenceItem) -> dict:
    finding = item.payload.get("finding", "none")  # packaging_inadequate / securing_loose / none
    s = {c: 0.0 for c in Cause}
    if finding == "packaging_inadequate":
        s[Cause.PACKAGING_FAILURE] = 1.0
    elif finding == "securing_loose":
        s[Cause.SECURING_FAILURE] = 1.0
    return s


SUPPORT_TABLE = {
    EvidenceType.SENSOR_ANOMALY: _support_sensor_anomaly,
    EvidenceType.PHOTOGRAPH: _support_photograph,
    EvidenceType.INSPECTION_NOTE: _support_inspection_note,
}


def evaluate_causes(items: list[EvidenceItem], theta: float, tau: float, margin_m: float) -> CauseResult:
    from .credibility import credible
    cred = credible(items, theta)

    totals = {c: 0.0 for c in Cause}
    weight_sums = {c: 0.0 for c in Cause}
    any_nonzero = False

    for item in cred:
        fn = SUPPORT_TABLE.get(item.etype)
        if fn is None:
            continue
        s_ic = fn(item)
        for cause, val in s_ic.items():
            if val != 0.0:
                any_nonzero = True
            totals[cause] += item.quality_score * val
            weight_sums[cause] += item.quality_score

    if not cred or not any_nonzero:
        return CauseResult(outcome=CauseOutcome.INSUFFICIENT, scores={})

    scores = {}
    for cause in Cause:
        if weight_sums[cause] > 0:
            scores[cause] = totals[cause] / weight_sums[cause]

    if not scores:
        return CauseResult(outcome=CauseOutcome.INSUFFICIENT, scores={})

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    qualifying = [(c, s) for c, s in ranked if s >= tau]

    if not qualifying:
        return CauseResult(outcome=CauseOutcome.INSUFFICIENT, scores=scores)

    if len(qualifying) == 1:
        return CauseResult(
            outcome=CauseOutcome.LEADING, scores=scores,
            leading_cause=qualifying[0][0],
            runner_up=ranked[1][0] if len(ranked) > 1 else None,
        )

    top_cause, top_score = qualifying[0]
    second_cause, second_score = qualifying[1]
    if (top_score - second_score) >= margin_m:
        return CauseResult(
            outcome=CauseOutcome.LEADING, scores=scores,
            leading_cause=top_cause, runner_up=second_cause,
        )

    return CauseResult(
        outcome=CauseOutcome.UNRESOLVED, scores=scores,
        plausible_causes=[c for c, _ in qualifying],
    )
