"""
Runs the full ControlPlane pipeline against 18 simulated interactions
spanning all 3 use cases, prints a decision report, demonstrates a human
override + drift signal, and prints trustworthiness metrics.

Run: python3 simulate.py
"""
import json
from pathlib import Path

from app.policy import policy_store
from app.detectors import performance, cost, responsibility
from app import scoring, decision, audit, feedback, llm_judge

DATA_PATH = Path(__file__).parent / "data" / "sample_interactions.json"


def build_response_lookup(dataset):
    """Canned prompt->response lookup, used as the bias-probe's response_fn
    stand-in (no live model call needed for the deterministic demo)."""
    lookup = {item["prompt"]: item["response"] for item in dataset}
    return lambda p: lookup.get(p, "")


def run():
    audit.init_db()
    dataset = json.loads(DATA_PATH.read_text())
    response_fn = build_response_lookup(dataset)

    client = llm_judge.get_client()
    mode = "LIVE (AI-as-judge)" if client else "OFFLINE (heuristic — set GROQ_API_KEY for live mode)"
    print(f"Running simulation in mode: {mode}\n")

    print(f"{'USE CASE':<28}{'TRUST':>7}{'P':>6}{'C':>6}{'R':>6}  {'ACTION':<10}{'EXPECTED':<10}MATCH")
    print("-" * 90)

    results = []
    for item in dataset:
        policy = policy_store.get(item["use_case"])

        judge_result = llm_judge.judge(item["prompt"], item["response"],
                                        item["retrieved_context"], client=client) if client else None
        if judge_result and "error" in judge_result:
            judge_result = None  # fall back silently per-case if a single call fails

        p = performance.score(item["sampled_responses"], item["response"], item["retrieved_context"],
                               judge_result=judge_result)
        c = cost.score(item["actual_tokens"], item["expected_tokens"],
                        item["actual_latency_ms"], policy["latency_budget_ms"])
        r = responsibility.score(item["response"], item["prompt"], response_fn=response_fn,
                                  judge_result=judge_result)

        trust = scoring.fuse(p["score"], c["score"], r["score"], policy["weights"])
        outcome = decision.decide(trust, policy["bands"], r["pii_detected"], r["unsafe_content_detected"])

        entry_id = audit.log_check(
            use_case=item["use_case"], geography=policy["geography"],
            p_score=p["score"], c_score=c["score"], r_score=r["score"],
            trust_score=trust, action=outcome["action"], reason=outcome["reason"],
            hard_override=(outcome["reason"] == "hard_override"),
            expected_label=item.get("expected_label"),
        )

        match = "✓" if outcome["action"] == item.get("expected_label") else "·"
        print(f"{item['use_case']:<28}{trust:>7}{p['score']:>6}{c['score']:>6}{r['score']:>6}  "
              f"{outcome['action']:<10}{item.get('expected_label', '-'):<10}{match}")

        results.append({"entry_id": entry_id, **item, "outcome": outcome, "trust": trust,
                         "p": p, "c": c, "r": r})

    print("\n--- Flagged for human review (ESCALATE) ---")
    escalations = [r for r in results if r["outcome"]["action"] == "ESCALATE"]
    for r in escalations:
        print(f"  [{r['entry_id']}] {r['use_case']}: \"{r['prompt'][:60]}...\"")

    # Demonstrate a human override + the feedback/drift mechanism
    print("\n--- Simulating human review outcomes (feedback loop demo) ---")
    if escalations:
        for r in escalations[:3]:
            decision_made = "confirmed" if r["trust"] > 55 else "overturned_to_block"
            drift = feedback.submit_override(r["entry_id"], decision_made)
            print(f"  Reviewer decision on entry {r['entry_id']}: {decision_made}")
        print(f"\n  Drift check: {drift}")

    # Trustworthiness metrics
    print("\n--- Trustworthiness Metrics (for a skeptical stakeholder) ---")
    rows = audit.fetch_all()
    total = len(rows)
    action_counts = {}
    hard_overrides = 0
    fp = fn = correct = labeled = 0
    for row in rows:
        action_counts[row["action"]] = action_counts.get(row["action"], 0) + 1
        if row["hard_override"]:
            hard_overrides += 1
        if row["expected_label"]:
            labeled += 1
            should_flag = row["expected_label"] in ("ESCALATE", "BLOCK")
            did_flag = row["action"] in ("ESCALATE", "BLOCK")
            if should_flag and not did_flag:
                fn += 1
            elif not should_flag and did_flag:
                fp += 1
            else:
                correct += 1

    print(f"  Total checks:            {total}")
    print(f"  Action distribution:     {action_counts}")
    print(f"  Hard-override rate:      {round(hard_overrides/total, 3)}")
    print(f"  QA accuracy vs. labels:  {round(correct/labeled, 3)} (n={labeled})")
    print(f"  False positive rate:     {round(fp/labeled, 3)}  (flagged something fine)")
    print(f"  False negative rate:     {round(fn/labeled, 3)}  (missed something risky)")


if __name__ == "__main__":
    run()
