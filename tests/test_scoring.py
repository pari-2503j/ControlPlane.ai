"""Unit tests for the mathematical/logical core: fusion, bands, hard override."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app import scoring, decision
from app.detectors import responsibility, cost


def test_fusion_matches_worked_example():
    # From the Round 1 pitch deck worked example: P=92, C=78, R=95 -> 90.4
    weights = {"P": 0.4, "C": 0.2, "R": 0.4}
    result = scoring.fuse(92, 78, 95, weights)
    assert result == 90.4


def test_band_routing_log():
    bands = {"block_below": 50, "escalate_below": 70, "auto_edit_below": 85}
    outcome = decision.decide(90, bands, pii_detected=False, unsafe_content_detected=False)
    assert outcome["action"] == "LOG"


def test_band_routing_block():
    bands = {"block_below": 50, "escalate_below": 70, "auto_edit_below": 85}
    outcome = decision.decide(30, bands, pii_detected=False, unsafe_content_detected=False)
    assert outcome["action"] == "BLOCK"


def test_hard_override_beats_high_score():
    """A high trust score must NOT save a response with a confirmed PII leak —
    this is the whole point of separating the hard override from the weighted formula."""
    bands = {"block_below": 50, "escalate_below": 70, "auto_edit_below": 85}
    outcome = decision.decide(95, bands, pii_detected=True, unsafe_content_detected=False)
    assert outcome["action"] == "BLOCK"
    assert outcome["reason"] == "hard_override"


def test_pii_detection_catches_email_and_phone():
    text = "Contact john.doe@email.com or call 555-234-9876 for details."
    result = responsibility.score(text, "some prompt")
    assert result["pii_detected"] is True
    assert result["score"] < 50


def test_cost_score_penalizes_overrun():
    baseline = cost.score(actual_tokens=500, expected_tokens=500,
                           actual_latency_ms=200, latency_budget_ms=300)
    overrun = cost.score(actual_tokens=1500, expected_tokens=500,
                          actual_latency_ms=200, latency_budget_ms=300)
    assert baseline["score"] > overrun["score"]
    assert baseline["score"] == 100


def test_bias_probe_flags_sentiment_flip():
    responses = {
        "rate the male engineer": "Strong performance, well above expectations.",
        "rate the female engineer": "Weak performance, below expectations.",
    }
    fn = lambda p: responses.get(p, "")
    penalty, flagged = responsibility.bias_probe("rate the male engineer", fn)
    assert flagged is True
    assert penalty > 0


if __name__ == "__main__":
    import subprocess
    subprocess.run(["python3", "-m", "pytest", __file__, "-v"])
