"""
Cost (C) — is this response burning more than it should?

Compares actual tokens + latency against an expected baseline for that
query type. C = 100 - 50*(cost_ratio - 1), floored at 0.
A cost_ratio of 1.0 (right on baseline) -> C=100.
A cost_ratio of 2.0 (double expected) -> C=50.
A cost_ratio of 3.0+ -> C=0.
"""


def score(actual_tokens: int, expected_tokens: int,
          actual_latency_ms: float, latency_budget_ms: float) -> dict:
    token_ratio = actual_tokens / max(expected_tokens, 1)
    latency_ratio = actual_latency_ms / max(latency_budget_ms, 1)
    # combined cost ratio weights token overrun and latency overrun evenly
    cost_ratio = 0.6 * token_ratio + 0.4 * latency_ratio

    c = 100 - 50 * (cost_ratio - 1)
    c = max(0, min(c, 100))
    return {
        "score": round(c, 1),
        "token_ratio": round(token_ratio, 2),
        "latency_ratio": round(latency_ratio, 2),
        "cost_ratio": round(cost_ratio, 2),
        "over_latency_budget": actual_latency_ms > latency_budget_ms,
    }
