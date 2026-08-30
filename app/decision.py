"""
Decision engine.

Two layers, deliberately kept separate (Round 1 rationale, restated for
Round 2's real-world framing):

  1. HARD OVERRIDE — deterministic PII/safety hits bypass the weighted
     formula entirely. This is the direct answer to the brief's
     over-flagging vs under-flagging tradeoff: some categories of harm
     are non-negotiable and must NOT be averaged away by strong P/C scores.

  2. BAND ROUTING — everything else is routed by the fused Trust Score
     against the active policy's thresholds. Bands are *per use case*,
     which is how a single engine serves a low-latency customer chatbot
     and a high-scrutiny regulated tool without one-size-fits-all rules.
"""


def decide(trust_score: float, bands: dict, pii_detected: bool,
           unsafe_content_detected: bool) -> dict:
    if pii_detected or unsafe_content_detected:
        return {
            "action": "BLOCK",
            "reason": "hard_override",
            "detail": "pii_detected" if pii_detected else "unsafe_content_detected",
        }

    if trust_score < bands["block_below"]:
        action = "BLOCK"
    elif trust_score < bands["escalate_below"]:
        action = "ESCALATE"
    elif trust_score < bands["auto_edit_below"]:
        action = "AUTO_EDIT"
    else:
        action = "LOG"

    return {"action": action, "reason": "score_band", "detail": f"trust_score={trust_score}"}
