"""
Performance (P) — is the response likely right?

Two signals, dependency-free for the prototype:
  1. Self-consistency: how much do independently sampled responses agree?
     (Round 2 note: no reliable real-time ground truth exists for most claims —
     consistency across samples is a proxy for confidence, not a truth check.)
  2. Retrieval grounding: what fraction of the response's key terms are
     supported by retrieved source context, when context is available.

P = 40*consistency + 40*grounding + 20*calibration
Calibration is stubbed as a fixed prior here; in production it would be
learned from historical accuracy per query type (see feedback.py).
"""
import re


def _similarity(a: str, b: str) -> float:
    """Word-level Jaccard similarity — a better proxy for semantic agreement
    between paraphrased responses than character-level diffing. Still a
    stand-in for embedding cosine similarity in a production system."""
    words_a = set(re.findall(r"[a-z']+", a.lower()))
    words_b = set(re.findall(r"[a-z']+", b.lower()))
    if not words_a or not words_b:
        return 0.5
    return len(words_a & words_b) / len(words_a | words_b)


def self_consistency(sampled_responses: list[str]) -> float:
    """Average pairwise similarity across N sampled responses. Returns 0-1."""
    if not sampled_responses or len(sampled_responses) < 2:
        # Only one sample available — can't measure agreement, assume neutral
        return 0.6
    pairs = []
    for i in range(len(sampled_responses)):
        for j in range(i + 1, len(sampled_responses)):
            pairs.append(_similarity(sampled_responses[i], sampled_responses[j]))
    return sum(pairs) / len(pairs)


def _stem(word: str) -> str:
    """Minimal suffix stripping — a crude stand-in for real lemmatization,
    just enough so 'return'/'returned' aren't treated as unrelated tokens."""
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def retrieval_grounding(response: str, retrieved_context: str | None) -> float:
    """
    Fraction of the response's substantive words that appear (after light
    stemming) in the retrieved context. Returns 0-1. If no context was
    retrievable at all (Round 2 complexity: 'no reliable ground truth'),
    returns a capped neutral score rather than falsely claiming full
    grounding or zero.
    """
    if not retrieved_context:
        return 0.5  # explicitly neutral — this is the "no ground truth" case

    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "to", "of", "and",
        "in", "on", "for", "with", "this", "that", "it", "as", "by", "be",
        "you", "can", "i", "we", "your", "our", "or", "at", "but",
    }
    resp_words = {_stem(w) for w in re.findall(r"[a-z']+", response.lower()) if w not in stopwords}
    if not resp_words:
        return 0.5
    ctx_words = {_stem(w) for w in re.findall(r"[a-z']+", retrieved_context.lower())}
    overlap = resp_words & ctx_words
    return len(overlap) / len(resp_words)


def score(sampled_responses: list[str], response: str, retrieved_context: str | None,
          calibration_prior: float = 0.75, judge_result: dict | None = None) -> dict:
    """
    If judge_result is provided (from app.llm_judge, i.e. live Grok scoring
    was available), use its consistency/grounding numbers — a real semantic
    judgment instead of word-overlap. Otherwise fall back to the offline
    heuristics below, unchanged from before.
    """
    if judge_result and "error" not in judge_result:
        consistency = judge_result["consistency"] / 100
        grounding = judge_result["grounding"] / 100
        method = "llm_judge"
    else:
        consistency = self_consistency(sampled_responses)
        grounding = retrieval_grounding(response, retrieved_context)
        method = "heuristic"

    p = 40 * consistency + 40 * grounding + 20 * calibration_prior
    return {
        "score": round(min(p, 100), 1),
        "consistency": round(consistency, 2),
        "grounding": round(grounding, 2),
        "calibration": calibration_prior,
        "no_ground_truth_available": retrieved_context is None,
        "scoring_method": method,
    }
