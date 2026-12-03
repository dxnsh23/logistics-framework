"""
The three baselines named in the report, for comparison against the proposed
framework. Each returns an (estimated_time, estimated_interval, named_party)
tuple so the same evaluation code can score all four methods uniformly.
"""

from .models import Shipment, EvidenceType


def first_bad_checkpoint(shipment: Shipment):
    """Uses only the last-undamaged / first-damaged inspections -> I0 itself."""
    goods = [e for e in shipment.evidence if e.etype == EvidenceType.CHECKPOINT_GOOD]
    bads = [e for e in shipment.evidence if e.etype == EvidenceType.CHECKPOINT_BAD]
    if not goods or not bads:
        return None, None, None
    start = max(e.timestamp for e in goods)
    end = min(e.timestamp for e in bads)
    midpoint = start + (end - start) / 2
    party = _party_at(shipment, midpoint)
    return midpoint, (start, end), party


def anomaly_only(shipment: Shipment):
    """Picks the most prominent sensor anomaly by raw magnitude, ignoring quality/corroboration."""
    anomalies = [e for e in shipment.evidence if e.etype == EvidenceType.SENSOR_ANOMALY]
    if not anomalies:
        return None, None, None
    best = max(anomalies, key=lambda e: e.payload.get("magnitude", 0.0))
    party = _party_at(shipment, best.timestamp)
    return best.timestamp, (best.timestamp, best.timestamp), party


def custody_only(shipment: Shipment):
    """Names whichever custodian overlaps the estimated time from anomaly_only (or I0 midpoint)."""
    t, _, _ = anomaly_only(shipment)
    if t is None:
        t, _, _ = first_bad_checkpoint(shipment)
    if t is None:
        return None, None, None
    party = _party_at(shipment, t)
    return t, (t, t), party


def _party_at(shipment: Shipment, t):
    for stage in shipment.custody_timeline:
        if stage.start <= t <= stage.end:
            return stage.party
    return None
