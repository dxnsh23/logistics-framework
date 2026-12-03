# Context-Aware Framework for Logistic Incident Reconstruction — Prototype

A working implementation of the 7-module pipeline described in the Review-1 report
(`212224040151-Miniproject-ODD-26-27-CSE-w1-report-Review1.pdf`), built so the
Review-2 evaluation (damage-localization error, interval coverage, cause-classification
F1, custody-stage attribution accuracy, abstention rate, false-attribution rate) can
actually be run and reported, not just planned.

## Web demo (for the mentor meeting)

```bash
python app.py          # opens http://127.0.0.1:8000 in your browser
```

Pick any of the 8 scenarios (or "Custom"), edit evidence/custody/thresholds, and the report
updates live: verdict, timeline, step-by-step reasoning, evidence credibility, cause scores,
and a tamper-detection demo. Shortcuts: `?scenario=5` and `?scenario=1&tamper=e2` in the URL.
The page runs the same `run_pipeline()` as `evaluate.py`; no extra installs (stdlib only).

## Architecture → code map

| Report module                     | File                              |
|------------------------------------|-----------------------------------|
| 1. Evidence Collection              | `framework/models.py`             |
| 2. Evidence Credibility Assessment (Qi) | `framework/credibility.py`    |
| 3. Damage Localization (I0 → Ir)    | `framework/localization.py`       |
| 4. Competing-Cause Evaluation (Sc)  | `framework/causes.py`             |
| 5. Custody Mapping                  | `framework/custody.py`            |
| 6. Evidence-Based Assessment        | `framework/assessment.py`         |
| 7. Evidence Preservation (SHA-256 + audit trail) | `framework/preservation.py` |
| Pipeline orchestration              | `framework/pipeline.py`           |
| 8 planned simulated scenarios       | `framework/scenarios.py`          |
| 3 baselines                         | `framework/baselines.py`          |
| Evaluation harness (all metrics)    | `evaluate.py`                     |
| Tamper-detection demo               | `demo_tamper_detection.py`        |
| Web demo server / page / JSON glue | `app.py`, `web/index.html`, `framework/serialize.py` |

Every formula in the code (`Qi = αCi + βRi + γTi + δFi`, the five interval-refinement
rules, `Sc = Σ(Qi·sic)/ΣQi`, the (a)–(d) decision rules) is implemented exactly as
written in the report, with comments pointing back to the relevant paragraph, so a
reviewer can check the code against the spec line by line.

## Run it

```bash
python3 evaluate.py              # full metrics table, all 8 scenarios, 4 methods
python3 demo_tamper_detection.py # shows the SHA-256 audit trail catching an edited record
```

No third-party dependencies — pure Python 3.10+ standard library.

## What the current run shows (simulated scenarios only — see caveat below)

- The proposed framework achieves **0% false-attribution rate** across the 8 planned
  scenarios, versus 12.5–50% for the three naive baselines (first-bad-checkpoint,
  anomaly-only, custody-only).
- It abstains ("Unresolved"/"Insufficient Evidence") on 50% of scenarios — exactly the
  cases engineered to be genuinely ambiguous (sensor drift, conflicting photo vs.
  sensor, lost logs, a shock with no resulting damage). This is the trade-off your
  report argues for: **a system that knows when not to make a claim is more
  trustworthy than one that always answers.**
- Cause classification: precision 1.00, recall 0.80, macro-F1 0.89 on the scenarios
  with ground-truth causes.
- The audit trail correctly flags a record whose payload was edited after collection,
  while leaving the credibility score (Step 2) computed from the original evidence
  untouched — demonstrating that integrity-checking and credibility-assessment are
  genuinely separate, as the report insists they must be.

**Caveat, stated explicitly so you don't get tripped up defending it:** these 8
scenarios are small and hand-authored to match the "Planned Simulated Incident
Scenarios" list in your report. They're enough to prove the pipeline runs end-to-end
and behaves the way the report claims it should, but they are *not* the calibration/
test split your report promises. For Review 2 you should:

1. Generate a larger, randomized battery of scenarios per category (e.g. 30–50 each),
   split into calibration vs. test sets.
2. Tune `theta`, `tau`, `margin_m`, and the credibility weights **only** on the
   calibration set (see `PipelineParams` in `framework/pipeline.py`), then freeze them
   before running the test set — exactly as Section 3's "Evaluation Protocol" requires.
3. Re-run `evaluate.py` on the frozen test set only, and report those numbers.

## Known simplifications to flag to your supervisor

- The support-value rule table in `causes.py` (`SUPPORT_TABLE`) is a first-pass version
  covering shock/temperature/vibration anomalies, photo conditions, and inspection
  findings. It should be reviewed and possibly extended before calibration.
- `AuditTrail` is in-memory; swap in an actual append-only store (a write-once log file,
  or a database with revocation-less inserts) for anything beyond prototype demonstration.
- The "corroboration window" rule (Step 3, rule 3) required an implementation choice:
  how close in time must independent evidence be to corroborate an anomaly window. The
  prototype uses the overlap of each item's own clock-error (`eps`) window; this is a
  reasonable reading of the report but isn't pinned down numerically there, so it's
  worth a sentence in your Review-2 writeup noting it as a modeling decision.
