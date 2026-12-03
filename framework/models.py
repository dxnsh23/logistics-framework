"""
Core data models for the Context-Aware Framework for Logistic Incident Reconstruction.

These classes mirror the vocabulary used in the Review-1 report:
  - EvidenceItem carries the four quality indicators (C, R, T, F) and, once
    scored, its quality score Q_i.
  - CustodyStage represents one party's custody window over the shipment.
  - Shipment bundles everything needed to run the pipeline on one case,
    plus (for simulated scenarios only) the ground truth used for evaluation.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional


class EvidenceType(Enum):
    CHECKPOINT_GOOD = "checkpoint_good"      # confirms cargo undamaged at time t
    CHECKPOINT_BAD = "checkpoint_bad"        # confirms cargo damaged at time t
    SENSOR_ANOMALY = "sensor_anomaly"        # e.g. shock, temperature excursion
    PHOTOGRAPH = "photograph"                # timestamped photo of cargo condition
    INSPECTION_NOTE = "inspection_note"      # human inspection report


class Cause(Enum):
    HANDLING_IMPACT = "handling_impact"
    PACKAGING_FAILURE = "packaging_failure"
    SECURING_FAILURE = "securing_failure"
    TEMPERATURE_EXCURSION = "temperature_excursion"


@dataclass
class EvidenceItem:
    item_id: str
    etype: EvidenceType
    timestamp: datetime
    source: str                      # e.g. "truck_shock_sensor_7", "port_inspector_A"
    clock_error_minutes: float = 0.0  # epsilon: possible clock error of this source

    # Raw indicators in [0, 1], supplied by the evidence-generation / ingestion layer.
    consistency: float = 1.0          # C_i
    reliability: float = 1.0          # R_i
    temporal_quality: float = 1.0     # T_i
    corroboration: float = 0.0        # F_i

    # Free-form payload (e.g. shock magnitude, temperature reading) used by
    # Step 4's support-value rule table.
    payload: dict = field(default_factory=dict)

    # Filled in by the Evidence Credibility Assessment module (Step 2).
    quality_score: Optional[float] = None

    @property
    def eps(self) -> timedelta:
        return timedelta(minutes=self.clock_error_minutes)


@dataclass
class CustodyStage:
    party: str
    start: datetime
    end: datetime


@dataclass
class Shipment:
    shipment_id: str
    evidence: list  # list[EvidenceItem]
    custody_timeline: list  # list[CustodyStage], in chronological order

    # Ground truth — present only for simulated scenarios, used for evaluation.
    true_damage_time: Optional[datetime] = None
    true_cause: Optional[Cause] = None
    true_custody_party: Optional[str] = None
    scenario_name: Optional[str] = None
