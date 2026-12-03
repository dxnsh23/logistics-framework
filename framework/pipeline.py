"""
Orchestrates the full seven-module pipeline (Fig. 1 of the Review-1 report)
on one Shipment and returns a single PipelineResult bundling every
intermediate result, so the evaluation harness can compute all the metrics
listed in the report without recomputing anything.
"""

from dataclasses import dataclass, field

from .models import Shipment
from .credibility import score_evidence, CredibilityWeights
from .localization import localize_damage, LocalizationResult
from .causes import evaluate_causes, CauseResult
from .custody import map_custody, CustodyMappingResult
from .assessment import assess, AssessmentReport
from .preservation import AuditTrail


@dataclass
class PipelineParams:
    theta: float = 0.5   # evidence-credibility threshold
    tau: float = 0.3     # minimum cause support level
    margin_m: float = 0.2  # margin between leading causes
    weights: CredibilityWeights = field(default_factory=CredibilityWeights)


@dataclass
class PipelineResult:
    shipment: Shipment
    localization: LocalizationResult
    cause: CauseResult
    custody: CustodyMappingResult
    assessment: AssessmentReport
    audit_trail: AuditTrail


def run_pipeline(shipment: Shipment, params: PipelineParams = None) -> PipelineResult:
    params = params or PipelineParams()

    # Step 7 (part 1): hash every record as it's "collected".
    trail = AuditTrail()
    for item in shipment.evidence:
        trail.record(item.item_id, {
            "etype": item.etype.value, "timestamp": str(item.timestamp),
            "source": item.source, "payload": item.payload,
        })

    # Step 2: credibility scoring.
    score_evidence(shipment.evidence, params.weights)

    # Step 3: damage localization.
    loc = localize_damage(shipment.evidence, params.theta)

    # Step 4: competing-cause evaluation.
    cause = evaluate_causes(shipment.evidence, params.theta, params.tau, params.margin_m)

    # Step 5: custody mapping.
    custody = map_custody(loc, shipment.custody_timeline)

    # Step 6: evidence-based assessment.
    report = assess(loc, cause, custody)

    # Step 7 (part 2): hash the final report too.
    trail.record(f"{shipment.shipment_id}_report", {
        "confidence": report.confidence.value,
        "named_cause": report.named_cause,
        "named_party": report.named_party,
    })

    return PipelineResult(
        shipment=shipment, localization=loc, cause=cause,
        custody=custody, assessment=report, audit_trail=trail,
    )
