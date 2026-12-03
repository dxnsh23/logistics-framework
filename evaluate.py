"""
Runs all 8 simulated scenarios through the proposed framework and the three
baselines, and reports every metric listed in Section 3 ("Evaluation
Metrics") of the Review-1 report:

  - Damage-localization error (median, minutes)
  - Interval coverage (%) and average interval width (minutes)
  - Cause-classification precision / recall / macro-F1 (on LEADING-cause cases only)
  - Custody-stage attribution accuracy
  - Abstention rate and false-attribution rate
  - (Optionally) the same metrics recomputed under a degraded-evidence sweep

NOTE: all scenarios are simulated with known ground truth, as required by
the report. These numbers describe the prototype's behavior on simulated
scenarios ONLY and must never be reported as real-world performance.
"""

import copy
import statistics
from collections import defaultdict

from framework.scenarios import all_scenarios
from framework.pipeline import run_pipeline, PipelineParams
from framework.causes import CauseOutcome
from framework.assessment import Confidence
from framework import baselines as bl


def run_proposed(scenarios, params=None):
    rows = []
    for s in scenarios:
        s_copy = copy.deepcopy(s)
        result = run_pipeline(s_copy, params)
        rows.append({
            "scenario": s.scenario_name,
            "true_time": s.true_damage_time,
            "true_cause": s.true_cause,
            "true_party": s.true_custody_party,
            "est_midpoint": result.localization.midpoint,
            "ir_start": result.localization.ir_start,
            "ir_end": result.localization.ir_end,
            "width_min": result.localization.width_minutes,
            "named_cause": result.assessment.named_cause,
            "named_party": result.assessment.named_party,
            "confidence": result.assessment.confidence,
            "cause_outcome": result.cause.outcome,
            "audit_ok": result.audit_trail.verify_chain(),
        })
    return rows


def run_baseline(scenarios, fn):
    rows = []
    for s in scenarios:
        est_time, interval, party = fn(s)
        rows.append({
            "scenario": s.scenario_name,
            "true_time": s.true_damage_time,
            "true_party": s.true_custody_party,
            "est_midpoint": est_time,
            "interval": interval,
            "named_party": party,
        })
    return rows


def minutes_diff(a, b):
    return abs((a - b).total_seconds()) / 60.0


def summarize_proposed(rows):
    located = [r for r in rows if r["true_time"] is not None]

    errors = [minutes_diff(r["est_midpoint"], r["true_time"]) for r in located]
    coverage_hits = [r["ir_start"] <= r["true_time"] <= r["ir_end"] for r in located]
    widths = [r["width_min"] for r in rows]

    # Cause classification: only over cases where a leading cause was reported AND ground truth exists.
    cause_cases = [r for r in rows if r["cause_outcome"] == CauseOutcome.LEADING and r["true_cause"] is not None]
    tp = sum(1 for r in cause_cases if r["named_cause"] == r["true_cause"].value)
    precision = tp / len(cause_cases) if cause_cases else None
    # recall here = tp / all scenarios that truly had an identifiable cause
    true_cause_cases = [r for r in rows if r["true_cause"] is not None]
    recall = tp / len(true_cause_cases) if true_cause_cases else None
    f1 = (2 * precision * recall / (precision + recall)) if (precision and recall and (precision + recall) > 0) else None

    # Custody attribution accuracy (only where framework named a party and truth exists).
    party_cases = [r for r in rows if r["named_party"] is not None and r["true_party"] is not None]
    party_correct = sum(1 for r in party_cases if r["named_party"] == r["true_party"])
    custody_acc = party_correct / len(party_cases) if party_cases else None

    abstentions = sum(1 for r in rows if r["confidence"] == Confidence.UNRESOLVED)
    abstention_rate = abstentions / len(rows)

    false_attrib = sum(
        1 for r in rows
        if r["named_party"] is not None and r["true_party"] is not None and r["named_party"] != r["true_party"]
    )
    false_attribution_rate = false_attrib / len(rows)

    audit_integrity = all(r["audit_ok"] for r in rows)

    return {
        "median_localization_error_min": statistics.median(errors) if errors else None,
        "interval_coverage_pct": sum(coverage_hits) / len(coverage_hits) if coverage_hits else None,
        "avg_interval_width_min": statistics.mean(widths) if widths else None,
        "cause_precision": precision, "cause_recall": recall, "cause_macro_f1": f1,
        "custody_attribution_accuracy": custody_acc,
        "abstention_rate": abstention_rate,
        "false_attribution_rate": false_attribution_rate,
        "audit_trail_intact": audit_integrity,
        "n_scenarios": len(rows),
    }


def summarize_baseline(rows):
    located = [r for r in rows if r["true_time"] is not None and r["est_midpoint"] is not None]
    errors = [minutes_diff(r["est_midpoint"], r["true_time"]) for r in located]
    coverage_hits = [r["interval"][0] <= r["true_time"] <= r["interval"][1] for r in located]
    widths = [minutes_diff(r["interval"][1], r["interval"][0]) for r in rows if r["interval"] is not None]

    party_cases = [r for r in rows if r["named_party"] is not None and r["true_party"] is not None]
    party_correct = sum(1 for r in party_cases if r["named_party"] == r["true_party"])
    custody_acc = party_correct / len(party_cases) if party_cases else None
    false_attrib = sum(
        1 for r in rows
        if r["named_party"] is not None and r["true_party"] is not None and r["named_party"] != r["true_party"]
    )
    false_attribution_rate = false_attrib / len(rows)

    return {
        "median_localization_error_min": statistics.median(errors) if errors else None,
        "interval_coverage_pct": sum(coverage_hits) / len(coverage_hits) if coverage_hits else None,
        "avg_interval_width_min": statistics.mean(widths) if widths else None,
        "custody_attribution_accuracy": custody_acc,
        "false_attribution_rate": false_attribution_rate,
        "n_scenarios": len(rows),
    }


def fmt(v, pct=False, dp=2):
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return str(v)
    return f"{v*100:.1f}%" if pct else f"{v:.{dp}f}"


def main():
    scenarios = all_scenarios()

    proposed_rows = run_proposed(scenarios)
    fb_rows = run_baseline(scenarios, bl.first_bad_checkpoint)
    ao_rows = run_baseline(scenarios, bl.anomaly_only)
    co_rows = run_baseline(scenarios, bl.custody_only)

    print("=" * 78)
    print("PER-SCENARIO RESULT (Proposed Framework)")
    print("=" * 78)
    for r in proposed_rows:
        print(f"- {r['scenario']:<32} confidence={r['confidence'].value:<10} "
              f"cause={r['named_cause']} party={r['named_party']} "
              f"width={r['width_min']:.0f}min audit_ok={r['audit_ok']}")

    print()
    print("=" * 78)
    print("AGGREGATE METRICS  (SIMULATED SCENARIOS ONLY — not real-world performance)")
    print("=" * 78)

    s_prop = summarize_proposed(proposed_rows)
    s_fb = summarize_baseline(fb_rows)
    s_ao = summarize_baseline(ao_rows)
    s_co = summarize_baseline(co_rows)

    header = f"{'Metric':38}{'Proposed':12}{'FirstBad':12}{'AnomalyOnly':14}{'CustodyOnly':12}"
    print(header)
    print("-" * len(header))
    rows_to_print = [
        ("Median localization error (min)", "median_localization_error_min", False),
        ("Interval coverage (%)", "interval_coverage_pct", True),
        ("Avg interval width (min)", "avg_interval_width_min", False),
        ("Custody attribution accuracy", "custody_attribution_accuracy", True),
        ("False-attribution rate", "false_attribution_rate", True),
    ]
    for label, key, pct in rows_to_print:
        print(f"{label:38}{fmt(s_prop.get(key), pct):12}{fmt(s_fb.get(key), pct):12}"
              f"{fmt(s_ao.get(key), pct):14}{fmt(s_co.get(key), pct):12}")

    print()
    print("Proposed-framework-only metrics (no baseline equivalent):")
    print(f"  Cause precision / recall / macro-F1 : {fmt(s_prop['cause_precision'])} / "
          f"{fmt(s_prop['cause_recall'])} / {fmt(s_prop['cause_macro_f1'])}")
    print(f"  Abstention rate                     : {fmt(s_prop['abstention_rate'], pct=True)}")
    print(f"  Audit trail intact (all scenarios)  : {s_prop['audit_trail_intact']}")
    print(f"  N scenarios                         : {s_prop['n_scenarios']}")


if __name__ == "__main__":
    main()
