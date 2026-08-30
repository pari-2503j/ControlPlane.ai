"""
Feedback loop (Round 2 'Feedback loops' solutioning area).

This prototype demonstrates the MECHANISM, not a full retraining pipeline:
every human override is captured against its original audit entry. Once
overrides for a given use case cross a threshold, we surface a "drift
signal" — a concrete, inspectable trigger point where a real system would
kick off retraining of the detector thresholds/models (e.g. re-tuning the
bias probe's sensitivity, or the calibration prior in performance.py).

We deliberately do NOT fake an actual model retrain here — that would be
dishonest about what the prototype proves. What it proves is: overrides
are captured, attributable, and aggregate into an actionable signal.
"""
from collections import defaultdict
from app import audit

DRIFT_THRESHOLD = 3  # overrides on the same use_case before flagging drift


def submit_override(entry_id: int, human_decision: str):
    audit.record_human_override(entry_id, human_decision)
    return check_drift()


def check_drift() -> dict:
    rows = audit.fetch_all()
    overrides_by_use_case = defaultdict(int)
    for r in rows:
        if r["human_override"]:
            overrides_by_use_case[r["use_case"]] += 1

    drift_flags = {
        uc: count for uc, count in overrides_by_use_case.items()
        if count >= DRIFT_THRESHOLD
    }
    return {
        "override_counts": dict(overrides_by_use_case),
        "drift_detected_for": list(drift_flags.keys()),
        "note": (
            "Use cases listed in drift_detected_for have accumulated enough "
            "human corrections to justify retraining detector thresholds."
            if drift_flags else
            "No use case has crossed the retraining threshold yet."
        ),
    }
