"""
JSON <-> framework conversion and report building, used by the web demo (app.py).

The demo never re-implements any logic: it converts a JSON shipment into the
Shipment/EvidenceItem objects, calls the same run_pipeline() that evaluate.py
uses, and turns the result into a JSON report for the browser.
"""

import copy
from datetime import datetime, timedelta

from .models import Shipment, EvidenceItem, EvidenceType, CustodyStage, Cause
from .pipeline import run_pipeline, PipelineParams
from .credibility import CredibilityWeights, score_evidence
from .causes import SUPPORT_TABLE, CauseOutcome
from . import scenarios as scen

ISO = "%Y-%m-%dT%H:%M:%S"


# ---------------------------------------------------------------- parsing --

def _dt(value, label):
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except (ValueError, TypeError):
        raise ValueError(f"{label}: '{value}' is not a valid date/time (use e.g. 2026-11-01T12:00).")


def _num(d, key, default, lo, hi, label):
    v = d.get(key, default)
    try:
        v = float(v)
    except (ValueError, TypeError):
        raise ValueError(f"{label}: '{key}' must be a number.")
    if not (lo <= v <= hi):
        raise ValueError(f"{label}: '{key}' must be between {lo} and {hi}.")
    return v


def shipment_from_dict(d: dict) -> Shipment:
    if not isinstance(d, dict):
        raise ValueError("Shipment must be a JSON object.")

    custody = []
    for n, st in enumerate(d.get("custody_timeline") or [], 1):
        label = f"Custody stage {n}"
        start, end = _dt(st.get("start"), label), _dt(st.get("end"), label)
        if start >= end:
            raise ValueError(f"{label}: start must be before end.")
        custody.append(CustodyStage(str(st.get("party") or f"party_{n}"), start, end))
    if not custody:
        raise ValueError("Add at least one custody stage.")
    custody.sort(key=lambda s: s.start)

    evidence = []
    for n, e in enumerate(d.get("evidence") or [], 1):
        label = f"Evidence item {n}"
        try:
            etype = EvidenceType(e.get("type"))
        except ValueError:
            raise ValueError(f"{label}: unknown type '{e.get('type')}'.")
        evidence.append(EvidenceItem(
            item_id=str(e.get("item_id") or f"e{n}"),
            etype=etype,
            timestamp=_dt(e.get("timestamp"), label),
            source=str(e.get("source") or "unknown"),
            clock_error_minutes=_num(e, "clock_error_minutes", 0, 0, 100000, label),
            consistency=_num(e, "consistency", 1, 0, 1, label),
            reliability=_num(e, "reliability", 1, 0, 1, label),
            temporal_quality=_num(e, "temporal_quality", 1, 0, 1, label),
            corroboration=_num(e, "corroboration", 0, 0, 1, label),
            payload=dict(e.get("payload") or {}),
        ))
    if not evidence:
        raise ValueError("Add at least one evidence item.")
    ids = [i.item_id for i in evidence]
    if len(set(ids)) != len(ids):
        raise ValueError("Evidence IDs must be unique.")

    gt = d.get("ground_truth") or {}
    true_cause = None
    if gt.get("cause"):
        try:
            true_cause = Cause(gt["cause"])
        except ValueError:
            raise ValueError(f"Unknown ground-truth cause '{gt['cause']}'.")
    return Shipment(
        shipment_id=str(d.get("shipment_id") or "CUSTOM"),
        evidence=evidence, custody_timeline=custody,
        true_damage_time=_dt(gt["damage_time"], "Ground truth") if gt.get("damage_time") else None,
        true_cause=true_cause, true_custody_party=gt.get("custody_party"),
        scenario_name=d.get("scenario_name"),
    )


def shipment_to_dict(s: Shipment, description: str = "") -> dict:
    has_gt = s.true_damage_time or s.true_cause or s.true_custody_party
    return {
        "shipment_id": s.shipment_id,
        "scenario_name": s.scenario_name,
        "description": description,
        "custody_timeline": [
            {"party": c.party, "start": c.start.strftime(ISO), "end": c.end.strftime(ISO)}
            for c in s.custody_timeline
        ],
        "evidence": [{
            "item_id": i.item_id, "type": i.etype.value, "timestamp": i.timestamp.strftime(ISO),
            "source": i.source, "clock_error_minutes": i.clock_error_minutes,
            "consistency": i.consistency, "reliability": i.reliability,
            "temporal_quality": i.temporal_quality, "corroboration": i.corroboration,
            "payload": i.payload,
        } for i in s.evidence],
        "ground_truth": {
            "damage_time": s.true_damage_time.strftime(ISO) if s.true_damage_time else None,
            "cause": s.true_cause.value if s.true_cause else None,
            "custody_party": s.true_custody_party,
        } if has_gt else {"damage_time": None, "cause": None, "custody_party": None},
    }


def params_from_dict(d: dict) -> PipelineParams:
    d = d or {}
    p = PipelineParams(
        theta=_num(d, "theta", 0.5, 0, 1, "Parameters"),
        tau=_num(d, "tau", 0.3, 0, 1, "Parameters"),
        margin_m=_num(d, "margin_m", 0.2, 0, 2, "Parameters"),
    )
    w = d.get("weights")
    if w:
        p.weights = CredibilityWeights(*(float(w[k]) for k in ("alpha", "beta", "gamma", "delta")))
    return p


def scenarios_payload() -> dict:
    names = sorted(n for n in dir(scen) if n.startswith("scenario_"))
    docs = [(getattr(scen, n).__doc__ or "").strip() for n in names]
    out = []
    for s, doc in zip(scen.all_scenarios(), docs):
        out.append({"id": s.shipment_id, "name": s.scenario_name, "description": doc,
                    "shipment": shipment_to_dict(s, doc)})
    p = PipelineParams()
    return {"scenarios": out, "defaults": {"theta": p.theta, "tau": p.tau, "margin_m": p.margin_m}}


# --------------------------------------------------------------- reporting --

def _fmt(dt):
    return dt.strftime("%d %b %H:%M")


def _mins(m):
    m = round(m)
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def _nice(x):
    return x.replace("_", " ") if x else x


def _record_payload(item, shift=timedelta(0)):
    # Must match exactly what pipeline.run_pipeline() hashed at collection time.
    return {"etype": item.etype.value, "timestamp": str(item.timestamp + shift),
            "source": item.source, "payload": item.payload}


def _evidence_rows(items, theta):
    rows = []
    for i in items:
        fn = SUPPORT_TABLE.get(i.etype)
        support = {c.value: v for c, v in fn(i).items() if v != 0} if fn else {}
        q = i.quality_score or 0.0
        rows.append({
            "id": i.item_id, "type": i.etype.value, "timestamp": i.timestamp.strftime(ISO),
            "source": i.source, "clock_error_minutes": i.clock_error_minutes,
            "C": i.consistency, "R": i.reliability, "T": i.temporal_quality, "F": i.corroboration,
            "Q": round(q, 3), "credible": q >= theta, "payload": i.payload, "support": support,
        })
    return rows


def _custody_rows(timeline):
    return [{"party": c.party, "start": c.start.strftime(ISO), "end": c.end.strftime(ISO)} for c in timeline]


def analyze(body: dict) -> dict:
    shipment = shipment_from_dict(body.get("shipment"))
    params = params_from_dict(body.get("params"))
    tamper_id = body.get("tamper_item_id")
    shipment = copy.deepcopy(shipment)

    try:
        res = run_pipeline(shipment, params)
    except ValueError as e:
        # localize_damage() cannot build I0 without one credible 'good' and one credible 'bad' checkpoint.
        score_evidence(shipment.evidence, params.weights)
        return {
            "status": "no_interval", "message": str(e),
            "headline": "The framework cannot analyse this case: it needs at least one credible "
                        "'undamaged' checkpoint and one credible 'damaged' checkpoint to bracket the damage.",
            "evidence": _evidence_rows(shipment.evidence, params.theta),
            "custody": _custody_rows(shipment.custody_timeline),
            "params": {"theta": params.theta, "tau": params.tau, "margin_m": params.margin_m},
        }

    loc, cause, cust, a = res.localization, res.cause, res.custody, res.assessment
    rows = _evidence_rows(shipment.evidence, params.theta)
    n_cred = sum(r["credible"] for r in rows)
    dropped = [r["id"] for r in rows if not r["credible"]]
    i0_width = (loc.i0_end - loc.i0_start).total_seconds() / 60

    # ---- plain-English headline
    cause_n = _nice(a.named_cause)
    if a.named_cause and a.named_party:
        headline = (f"Damage most likely occurred between {_fmt(loc.ir_start)} and {_fmt(loc.ir_end)}, "
                    f"caused by {cause_n}, while the shipment was in {a.named_party}'s custody.")
    elif a.named_cause and cust.crosses_handover:
        headline = (f"Most likely cause: {cause_n}. But the damage window ({_fmt(loc.ir_start)}–{_fmt(loc.ir_end)}) "
                    f"spans a custody handover ({' → '.join(s.party for s in cust.candidate_stages)}), "
                    f"so no single party is named.")
    elif a.named_cause:
        headline = f"Most likely cause: {cause_n}, but no custody record covers the window, so no party can be named."
    else:
        headline = ("The framework abstains: the evidence is not strong enough to name a cause or a responsible party. "
                    f"Damage could only be narrowed to {_fmt(loc.ir_start)}–{_fmt(loc.ir_end)} "
                    f"({_mins(loc.width_minutes)}).")

    # ---- step-by-step explanation
    if loc.conflicting:
        loc_text = (f"Credible checkpoints bracket the damage to {_fmt(loc.i0_start)}–{_fmt(loc.i0_end)} "
                    f"({_mins(i0_width)}), but after allowing for clock error the checkpoints contradict each other, "
                    f"so no refinement was made.")
    elif loc.corroborated_windows:
        loc_text = (f"Credible checkpoints bracket the damage to {_fmt(loc.i0_start)}–{_fmt(loc.i0_end)} "
                    f"({_mins(i0_width)}). {loc.corroborated_windows} sensor anomaly window(s) were independently "
                    f"corroborated by a photo/inspection, narrowing it to {_fmt(loc.ir_start)}–{_fmt(loc.ir_end)} "
                    f"({_mins(loc.width_minutes)}).")
    else:
        loc_text = (f"Credible checkpoints bracket the damage to {_fmt(loc.i0_start)}–{_fmt(loc.i0_end)} "
                    f"({_mins(i0_width)}). No credible sensor anomaly was independently corroborated, so the interval "
                    f"was not narrowed further (final: {_mins(loc.width_minutes)}).")

    scores = {c.value: round(v, 3) for c, v in cause.scores.items()}
    if cause.outcome == CauseOutcome.LEADING:
        cause_text = (f"Leading cause: {_nice(cause.leading_cause.value)} "
                      f"(support {cause.scores[cause.leading_cause]:.2f}; at least {params.tau} was needed).")
    elif cause.outcome == CauseOutcome.UNRESOLVED:
        cause_text = (f"Several causes ({', '.join(_nice(c.value) for c in cause.plausible_causes)}) each reached the minimum support of "
                      f"{params.tau} without one clearly ahead (it needed a lead of {params.margin_m}), so none is named.")
    else:
        cause_text = f"No cause reached the minimum support of {params.tau} (or the evidence had no bearing), so none is named."

    if not cust.candidate_stages:
        cust_text = "No custody record overlaps the damage window."
    elif cust.crosses_handover:
        cust_text = "The window crosses a handover between " + " and ".join(s.party for s in cust.candidate_stages) + "."
    else:
        cust_text = f"The window falls entirely inside {cust.candidate_stages[0].party}'s custody."

    # ---- integrity check (Step 7), optionally simulating a post-collection edit
    integrity = []
    tamper_info = None
    by_id = {i.item_id: i for i in shipment.evidence}
    for entry in res.audit_trail.export():
        rid = entry["record_id"]
        if rid not in by_id:
            continue
        shift = timedelta(hours=1) if rid == tamper_id else timedelta(0)
        ok = res.audit_trail.verify_record(rid, _record_payload(by_id[rid], shift))
        integrity.append({"record_id": rid, "hash": entry["record_hash"], "ok": ok})
    if tamper_id in by_id:
        tamper_info = {"item_id": tamper_id, "change": "timestamp moved +1 hour after collection"}

    return {
        "status": "ok",
        "headline": headline,
        "assessment": {
            "confidence": a.confidence.value, "cause": a.named_cause, "party": a.named_party,
            "supporting": a.supporting_evidence_summary, "conflicting": a.conflicting_evidence_summary,
        },
        "localization": {
            "i0": [loc.i0_start.strftime(ISO), loc.i0_end.strftime(ISO)],
            "updated": [loc.updated_start.strftime(ISO), loc.updated_end.strftime(ISO)],
            "ir": [loc.ir_start.strftime(ISO), loc.ir_end.strftime(ISO)],
            "width_min": loc.width_minutes, "i0_width_min": i0_width,
            "conflicting": loc.conflicting, "flagged": loc.flagged,
            "corroborated_windows": loc.corroborated_windows,
        },
        "causes": {
            "outcome": cause.outcome.value, "scores": scores,
            "leading": cause.leading_cause.value if cause.leading_cause else None,
            "plausible": [c.value for c in (cause.plausible_causes or [])],
            "all": [c.value for c in Cause],
        },
        "custody": {
            "candidates": _custody_rows(cust.candidate_stages),
            "crosses_handover": cust.crosses_handover,
            "timeline": _custody_rows(shipment.custody_timeline),
        },
        "evidence": rows,
        "integrity": {"chain_ok": res.audit_trail.verify_chain(), "records": integrity, "tamper": tamper_info},
        "steps": [
            {"title": "1 · Score each piece of evidence",
             "text": f"{n_cred} of {len(rows)} pieces of evidence were trusted enough to use (minimum trust score {params.theta})."
                     + (f" Set aside as unreliable: {', '.join(dropped)}." if dropped else "")},
            {"title": "2 · Narrow down when it happened", "text": loc_text},
            {"title": "3 · Weigh the possible causes", "text": cause_text},
            {"title": "4 · Match against who had custody", "text": cust_text},
            {"title": "5 · Reach a conclusion (or abstain)",
             "text": f"Confidence: {a.confidence.value.upper()}. {a.supporting_evidence_summary} "
                     f"{a.conflicting_evidence_summary}".strip()},
            {"title": "6 · Preserve the evidence",
             "text": f"{len(integrity)} records + the final report were SHA-256 hashed into a hash-chained audit trail. "
                     f"Chain valid: {'yes' if res.audit_trail.verify_chain() else 'NO'}."},
        ],
        "ground_truth": _ground_truth(shipment, res),
        "params": {"theta": params.theta, "tau": params.tau, "margin_m": params.margin_m},
    }


def _ground_truth(s: Shipment, res):
    if not (s.true_damage_time or s.true_cause or s.true_custody_party or s.scenario_name):
        return None
    a, loc = res.assessment, res.localization
    abstained = a.named_cause is None and a.named_party is None
    expect_abstain = s.true_cause is None and s.true_custody_party is None
    return {
        "damage_time": s.true_damage_time.strftime(ISO) if s.true_damage_time else None,
        "cause": s.true_cause.value if s.true_cause else None,
        "custody_party": s.true_custody_party,
        "expect_abstain": expect_abstain,
        "abstained": abstained,
        "interval_contains_truth": (loc.ir_start <= s.true_damage_time <= loc.ir_end) if s.true_damage_time else None,
        "cause_correct": (a.named_cause == s.true_cause.value) if (s.true_cause and a.named_cause) else None,
        "party_correct": (a.named_party == s.true_custody_party) if (s.true_custody_party and a.named_party) else None,
        "false_attribution": (not expect_abstain and a.named_party is not None and a.named_party != s.true_custody_party)
                             or (expect_abstain and not abstained),
    }
