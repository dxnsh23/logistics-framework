"""
Step 3 — Damage Localization.

Implements the five-rule refinement of I0 = [T_last_good, T_first_bad] into
Ir exactly as specified in the Review-1 report, applied in order:

  (1) Select credible evidence (Q_i >= theta).
  (2) Tighten the bounds using credible checkpoints, with clock-error margin eps.
  (3) Build event windows around credible anomalies, cut to the updated interval,
      kept only if independently corroborated within the window.
  (4) Combine windows: intersection if all overlap, else fall back to the
      updated interval (never let conflicting windows look more precise than
      they are).
  (5) Validate Ir lies inside the updated interval, which lies inside I0.

A single-event assumption is used throughout, as stated in the report.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .models import EvidenceItem, EvidenceType
from .credibility import credible


@dataclass
class LocalizationResult:
    i0_start: datetime
    i0_end: datetime
    updated_start: datetime
    updated_end: datetime
    ir_start: datetime
    ir_end: datetime
    conflicting: bool          # True if step (2) could not be applied (updated_start > updated_end)
    flagged: bool              # True if step (5) validity check failed and I0/updated interval was returned instead
    corroborated_windows: int  # number of anomaly windows that passed the corroboration test

    @property
    def midpoint(self) -> datetime:
        return self.ir_start + (self.ir_end - self.ir_start) / 2

    @property
    def width_minutes(self) -> float:
        return (self.ir_end - self.ir_start).total_seconds() / 60.0


def _overlap(w1, w2):
    start = max(w1[0], w2[0])
    end = min(w1[1], w2[1])
    return (start, end) if start <= end else None


def localize_damage(items: list[EvidenceItem], theta: float) -> LocalizationResult:
    cred = credible(items, theta)

    checkpoints_good = [i for i in cred if i.etype == EvidenceType.CHECKPOINT_GOOD]
    checkpoints_bad = [i for i in cred if i.etype == EvidenceType.CHECKPOINT_BAD]

    if not checkpoints_good or not checkpoints_bad:
        raise ValueError(
            "Cannot establish I0: need at least one credible undamaged and "
            "one credible damaged checkpoint."
        )

    # I0 = [T_last_good, T_first_bad], from the credible checkpoints.
    i0_start = max(c.timestamp for c in checkpoints_good)
    i0_end = min(c.timestamp for c in checkpoints_bad)

    # --- Step (2): tighten the bounds -------------------------------------
    updated_start, updated_end = i0_start, i0_end
    for c in checkpoints_good:
        candidate = c.timestamp - c.eps
        updated_start = max(updated_start, candidate)
    for c in checkpoints_bad:
        candidate = c.timestamp + c.eps
        updated_end = min(updated_end, candidate)

    # Always cut to fit inside I0.
    updated_start = max(updated_start, i0_start)
    updated_end = min(updated_end, i0_end)

    if updated_start > updated_end:
        # Records conflict: keep I0, no refinement, flag as conflicting.
        return LocalizationResult(
            i0_start=i0_start, i0_end=i0_end,
            updated_start=i0_start, updated_end=i0_end,
            ir_start=i0_start, ir_end=i0_end,
            conflicting=True, flagged=False, corroborated_windows=0,
        )

    # --- Step (3): build event windows for credible anomalies --------------
    anomalies = [i for i in cred if i.etype == EvidenceType.SENSOR_ANOMALY]
    others = [i for i in cred if i.etype in (EvidenceType.PHOTOGRAPH, EvidenceType.INSPECTION_NOTE)]

    windows = []
    for a in anomalies:
        w_start = max(a.timestamp - a.eps, updated_start)
        w_end = min(a.timestamp + a.eps, updated_end)
        if w_start > w_end:
            continue  # anomaly window falls entirely outside the updated interval

        # Require at least one independent credible item pointing to a
        # condition change within the window (within that item's own clock error).
        corroborated = False
        for o in others:
            o_window = (o.timestamp - o.eps, o.timestamp + o.eps)
            if _overlap((w_start, w_end), o_window) is not None:
                corroborated = True
                break
        if corroborated:
            windows.append((w_start, w_end))

    # --- Step (4): combine windows -----------------------------------------
    if windows:
        combined = windows[0]
        all_overlap = True
        for w in windows[1:]:
            ov = _overlap(combined, w)
            if ov is None:
                all_overlap = False
                break
            combined = ov
        ir_start, ir_end = combined if all_overlap else (updated_start, updated_end)
    else:
        ir_start, ir_end = updated_start, updated_end

    # --- Step (5): validity check -------------------------------------------
    flagged = False
    valid = (i0_start <= updated_start <= ir_start <= ir_end <= updated_end <= i0_end)
    if not valid:
        ir_start, ir_end = updated_start, updated_end
        flagged = True

    return LocalizationResult(
        i0_start=i0_start, i0_end=i0_end,
        updated_start=updated_start, updated_end=updated_end,
        ir_start=ir_start, ir_end=ir_end,
        conflicting=False, flagged=flagged,
        corroborated_windows=len(windows),
    )
