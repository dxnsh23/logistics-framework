"""
Step 2 — Evidence Credibility Assessment.

Q_i = alpha*C_i + beta*R_i + gamma*T_i + delta*F_i,   alpha+beta+gamma+delta = 1

The prototype starts with equal weights (0.25 each), as stated in the report,
and exposes `score_evidence` so a sensitivity sweep over the weights can be
run later without touching the rest of the pipeline.
"""

from dataclasses import dataclass
from .models import EvidenceItem


@dataclass
class CredibilityWeights:
    alpha: float = 0.25  # weight on consistency
    beta: float = 0.25   # weight on source reliability
    gamma: float = 0.25  # weight on temporal-alignment quality
    delta: float = 0.25  # weight on cross-modal corroboration

    def __post_init__(self):
        total = self.alpha + self.beta + self.gamma + self.delta
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Weights must sum to 1.0, got {total}")


def score_evidence(items: list[EvidenceItem], weights: CredibilityWeights = None) -> list[EvidenceItem]:
    """Attach quality_score Q_i to every item in place, and return the list."""
    w = weights or CredibilityWeights()
    for item in items:
        item.quality_score = (
            w.alpha * item.consistency
            + w.beta * item.reliability
            + w.gamma * item.temporal_quality
            + w.delta * item.corroboration
        )
        item.quality_score = min(1.0, max(0.0, item.quality_score))
    return items


def credible(items: list[EvidenceItem], theta: float) -> list[EvidenceItem]:
    """Items with Q_i >= theta — the only items usable from Step 3 onward."""
    return [i for i in items if (i.quality_score or 0.0) >= theta]
