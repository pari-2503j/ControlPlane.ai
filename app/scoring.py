"""Fuses P, C, R sub-scores into one Trust Score using the active policy's weights."""


def fuse(p: float, c: float, r: float, weights: dict) -> float:
    trust = weights["P"] * p + weights["C"] * c + weights["R"] * r
    return round(trust, 1)
