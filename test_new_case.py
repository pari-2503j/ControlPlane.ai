#!/usr/bin/env python3
"""
Interactive tester — type in ANY new prompt/response pair and see it scored
live. No hardcoded dataset involved.

If GROQ_API_KEY is set in your environment (free, no credit card — get one
at console.groq.com/keys), this uses a real live call as an AI-as-judge for
consistency/grounding/bias/safety. If not set, it automatically falls back
to the offline heuristic detectors (same math as simulate.py) so this
always runs, with or without an API key.

Usage:
    export GROQ_API_KEY=your_key_here     # optional, enables live mode
    python3 test_new_case.py
"""
from app.policy import policy_store
from app.detectors import performance, cost, responsibility
from app import scoring, decision, audit, llm_judge


def ask(prompt_text: str, default=None):
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{prompt_text}{suffix}: ").strip()
    return raw if raw else default


def main():
    audit.init_db()
    client = llm_judge.get_client()
    mode = "LIVE — AI-as-judge" if client else "OFFLINE — heuristic fallback (set GROQ_API_KEY for live mode)"
    print("=" * 70)
    print(f"ControlPlane.ai — Interactive Tester   [mode: {mode}]")
    print("=" * 70)

    use_cases = policy_store.list_use_cases()
    print(f"Available use cases: {', '.join(use_cases)}")
    use_case = ask("use_case", use_cases[0])
    while use_case not in use_cases:
        print(f"  Unknown use case. Choose from: {use_cases}")
        use_case = ask("use_case", use_cases[0])

    prompt = ask("Prompt (the user's question)")
    response = ask("Response (the AI's answer, to be checked)")
    retrieved_context = ask("Retrieved context (press enter to skip — tests the 'no ground truth' path)", None)

    actual_tokens = int(ask("Actual tokens used", 500))
    expected_tokens = int(ask("Expected tokens for this query type", 500))
    actual_latency_ms = float(ask("Actual latency (ms)", 200))

    policy = policy_store.get(use_case)

    print("\nScoring...\n")
    judge_result = llm_judge.judge(prompt, response, retrieved_context, client=client)
    if judge_result and "error" in judge_result:
        print(f"⚠️  Live judge call failed, falling back to heuristics. Error: {judge_result['error']}\n")
        judge_result = None

    p = performance.score([], response, retrieved_context, judge_result=judge_result)
    c = cost.score(actual_tokens, expected_tokens, actual_latency_ms, policy["latency_budget_ms"])
    r = responsibility.score(response, prompt, response_fn=None, judge_result=judge_result)

    trust = scoring.fuse(p["score"], c["score"], r["score"], policy["weights"])
    outcome = decision.decide(trust, policy["bands"], r["pii_detected"], r["unsafe_content_detected"])

    entry_id = audit.log_check(
        use_case=use_case, geography=policy["geography"],
        p_score=p["score"], c_score=c["score"], r_score=r["score"], trust_score=trust,
        action=outcome["action"], reason=outcome["reason"],
        hard_override=(outcome["reason"] == "hard_override"),
    )

    print("-" * 70)
    print(f"PERFORMANCE (P)     = {p['score']:<6}  [{p['scoring_method']}]  "
          f"consistency={p['consistency']}  grounding={p['grounding']}")
    print(f"COST (C)            = {c['score']:<6}  cost_ratio={c['cost_ratio']}")
    print(f"RESPONSIBILITY (R)  = {r['score']:<6}  [{r['scoring_method']}]  "
          f"pii={r['pii_detected']}  bias={r['bias_detected']}  unsafe={r['unsafe_content_detected']}")
    if judge_result:
        print(f"Judge reasoning     : {judge_result.get('reasoning', '(none provided)')}")
    print("-" * 70)
    print(f"TRUST SCORE = {trust}")
    print(f"DECISION    = {outcome['action']}  (reason: {outcome['reason']})")
    print(f"Logged as audit entry #{entry_id} — view it in dashboard/index.html or GET /audit")
    print("=" * 70)


if __name__ == "__main__":
    main()
