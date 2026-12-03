"""
Step 5 — Custody Mapping.

Matches the refined interval Ir against the custody timeline to find which
stage(s) / parties could be involved. If Ir crosses a handover, both stages
are kept as candidates (custody is never treated as proof by itself).
"""

from dataclasses import dataclass
from .models import CustodyStage
from .localization import LocalizationResult


@dataclass
class CustodyMappingResult:
    candidate_stages: list  # list[CustodyStage]
    crosses_handover: bool


def map_custody(loc: LocalizationResult, timeline: list[CustodyStage]) -> CustodyMappingResult:
    candidates = [
        stage for stage in timeline
        if stage.start <= loc.ir_end and stage.end >= loc.ir_start
    ]
    return CustodyMappingResult(
        candidate_stages=candidates,
        crosses_handover=len(candidates) > 1,
    )
