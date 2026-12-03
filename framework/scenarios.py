"""
Builds the eight planned simulated incident scenarios listed in the Review-1
report (Section 3, "Planned Simulated Incident Scenarios"), each with known
ground truth for evaluation. All times/results here are SIMULATED, as the
report requires, and must never be presented as real-world performance.
"""

from datetime import datetime, timedelta
from .models import Shipment, EvidenceItem, EvidenceType, CustodyStage, Cause

BASE = datetime(2026, 11, 1, 8, 0, 0)


def _custody_timeline():
    return [
        CustodyStage("manufacturer", BASE, BASE + timedelta(hours=2)),
        CustodyStage("truck_carrier", BASE + timedelta(hours=2), BASE + timedelta(hours=6)),
        CustodyStage("port_operator", BASE + timedelta(hours=6), BASE + timedelta(hours=10)),
        CustodyStage("shipping_line", BASE + timedelta(hours=10), BASE + timedelta(hours=20)),
        CustodyStage("destination_warehouse", BASE + timedelta(hours=20), BASE + timedelta(hours=24)),
    ]


def scenario_1_credible_impact() -> Shipment:
    """Credible impact during handling that causes damage."""
    t_impact = BASE + timedelta(hours=4)
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=2), "mfg_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_impact, "truck_shock_sensor",
                      2, 0.9, 0.85, 0.95, 0.7, payload={"anomaly_kind": "shock", "magnitude": 0.9}),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, t_impact + timedelta(minutes=1), "truck_driver_phone",
                      1, 0.85, 0.8, 0.9, 0.7, payload={"condition": "crushed"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=6), "port_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
    ]
    s = Shipment("S1", ev, _custody_timeline(), true_damage_time=t_impact,
                 true_cause=Cause.HANDLING_IMPACT, true_custody_party="truck_carrier",
                 scenario_name="credible_impact_during_handling")
    return s


def scenario_2_shock_no_damage() -> Shipment:
    """Shock reading that does not result in cargo damage."""
    t_shock = BASE + timedelta(hours=3)
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=2), "mfg_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_shock, "truck_shock_sensor",
                      2, 0.85, 0.8, 0.9, 0.5, payload={"anomaly_kind": "shock", "magnitude": 0.75}),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, t_shock + timedelta(minutes=10), "truck_driver_phone",
                      1, 0.9, 0.85, 0.9, 0.7, payload={"condition": "intact"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=22), "warehouse_inspector",
                      0, 0.9, 0.85, 1.0, 0.5),
        EvidenceItem("e5", EvidenceType.INSPECTION_NOTE, BASE + timedelta(hours=21), "warehouse_inspector",
                      5, 0.8, 0.85, 0.85, 0.5, payload={"finding": "packaging_inadequate"}),
    ]
    s = Shipment("S2", ev, _custody_timeline(), true_damage_time=BASE + timedelta(hours=21, minutes=30),
                 true_cause=Cause.PACKAGING_FAILURE, true_custody_party="destination_warehouse",
                 scenario_name="shock_no_damage")
    return s


def scenario_3_preexisting_packaging() -> Shipment:
    """Cargo already poorly packaged before dispatch."""
    t_damage = BASE + timedelta(hours=1)
    ev = [
        EvidenceItem("e1", EvidenceType.INSPECTION_NOTE, BASE + timedelta(minutes=30), "mfg_inspector",
                      0, 0.9, 0.9, 0.95, 0.6, payload={"finding": "packaging_inadequate"}),
        EvidenceItem("e2", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(minutes=45), "mfg_inspector",
                      0, 0.7, 0.9, 0.95, 0.4),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, BASE + timedelta(hours=3), "truck_driver_phone",
                      1, 0.85, 0.8, 0.9, 0.6, payload={"condition": "loose_in_box"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=5), "port_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
    ]
    s = Shipment("S3", ev, _custody_timeline(), true_damage_time=t_damage,
                 true_cause=Cause.PACKAGING_FAILURE, true_custody_party="manufacturer",
                 scenario_name="preexisting_poor_packaging")
    return s


def scenario_4_overlapping_custody() -> Shipment:
    """Overlapping custody intervals caused by inaccurate timestamps."""
    t_impact = BASE + timedelta(hours=6, minutes=5)  # right at the handover
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=5), "truck_driver",
                      5, 0.9, 0.7, 0.8, 0.5),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_impact, "port_crane_sensor",
                      10, 0.85, 0.75, 0.85, 0.6, payload={"anomaly_kind": "shock", "magnitude": 0.8}),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, t_impact + timedelta(minutes=8), "port_worker_phone",
                      3, 0.8, 0.75, 0.85, 0.6, payload={"condition": "crushed"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=7), "port_inspector",
                      5, 0.9, 0.8, 0.85, 0.5),
    ]
    s = Shipment("S4", ev, _custody_timeline(), true_damage_time=t_impact,
                 true_cause=Cause.HANDLING_IMPACT, true_custody_party="port_operator",
                 scenario_name="overlapping_custody_handover")
    return s


def scenario_5_sensor_drift() -> Shipment:
    """Sensor drift producing an abnormal reading (should NOT trigger a false cause)."""
    t_drift = BASE + timedelta(hours=8)
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=6), "port_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_drift, "ship_temp_sensor_old",
                      0, 0.3, 0.25, 0.8, 0.1, payload={"anomaly_kind": "temperature", "magnitude": 0.6}),
        EvidenceItem("e3", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=18), "ship_inspector",
                      0, 0.9, 0.85, 1.0, 0.5),
    ]
    s = Shipment("S5", ev, _custody_timeline(), true_damage_time=None,
                 true_cause=None, true_custody_party=None,
                 scenario_name="sensor_drift_abnormal_reading")
    return s


def scenario_6_conflicting_photo() -> Shipment:
    """Photograph that conflicts with the sensor record."""
    t_shock = BASE + timedelta(hours=9)
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=6), "port_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_shock, "ship_shock_sensor",
                      5, 0.85, 0.8, 0.85, 0.5, payload={"anomaly_kind": "shock", "magnitude": 0.8}),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, t_shock + timedelta(minutes=15), "ship_crew_phone",
                      5, 0.85, 0.8, 0.85, 0.5, payload={"condition": "intact"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=19), "warehouse_inspector",
                      0, 0.9, 0.85, 1.0, 0.5),
    ]
    s = Shipment("S6", ev, _custody_timeline(), true_damage_time=None,
                 true_cause=None, true_custody_party=None,
                 scenario_name="conflicting_photo_vs_sensor")
    return s


def scenario_7_lost_logs() -> Shipment:
    """Logs lost during a communication outage (wide interval expected)."""
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=2), "mfg_inspector",
                      0, 1.0, 0.9, 1.0, 0.6),
        EvidenceItem("e2", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=20), "warehouse_inspector",
                      0, 0.9, 0.85, 1.0, 0.5),
    ]
    s = Shipment("S7", ev, _custody_timeline(), true_damage_time=None,
                 true_cause=None, true_custody_party=None,
                 scenario_name="logs_lost_communication_outage")
    return s


def scenario_8_handover_damage() -> Shipment:
    """Damage occurring near a custody handover (shipping_line -> destination_warehouse)."""
    t_impact = BASE + timedelta(hours=20, minutes=2)
    ev = [
        EvidenceItem("e1", EvidenceType.CHECKPOINT_GOOD, BASE + timedelta(hours=19), "ship_inspector",
                      2, 0.9, 0.8, 0.85, 0.5),
        EvidenceItem("e2", EvidenceType.SENSOR_ANOMALY, t_impact, "warehouse_dock_sensor",
                      3, 0.85, 0.8, 0.85, 0.6, payload={"anomaly_kind": "shock", "magnitude": 0.85}),
        EvidenceItem("e3", EvidenceType.PHOTOGRAPH, t_impact + timedelta(minutes=2), "warehouse_worker_phone",
                      2, 0.85, 0.8, 0.85, 0.6, payload={"condition": "crushed"}),
        EvidenceItem("e4", EvidenceType.CHECKPOINT_BAD, BASE + timedelta(hours=21), "warehouse_inspector",
                      2, 0.9, 0.85, 0.9, 0.5),
    ]
    s = Shipment("S8", ev, _custody_timeline(), true_damage_time=t_impact,
                 true_cause=Cause.HANDLING_IMPACT, true_custody_party="destination_warehouse",
                 scenario_name="damage_near_custody_handover")
    return s


def all_scenarios() -> list[Shipment]:
    return [
        scenario_1_credible_impact(),
        scenario_2_shock_no_damage(),
        scenario_3_preexisting_packaging(),
        scenario_4_overlapping_custody(),
        scenario_5_sensor_drift(),
        scenario_6_conflicting_photo(),
        scenario_7_lost_logs(),
        scenario_8_handover_damage(),
    ]
