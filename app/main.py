import os
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.policy import policy_store
from app.detectors import performance, cost, responsibility
from app import scoring, decision, audit, feedback, llm_judge

app = FastAPI(title="ControlPlane.ai — Responsible AI Checker")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
audit.init_db()


class CheckRequest(BaseModel):
    use_case: str
    prompt: str
    response: str
    sampled_responses: list[str] = []
    retrieved_context: str | None = None
    actual_tokens: int = 500
    expected_tokens: int = 500
    actual_latency_ms: float = 200
    expected_label: str | None = None  # optional, for QA/metrics only


class FeedbackRequest(BaseModel):
    entry_id: int
    human_decision: str  # "confirmed" | "overturned_to_block" | "overturned_to_allow"


class GenerateAndCheckRequest(BaseModel):
    use_case: str
    prompt: str
    retrieved_context: str | None = None


def _demo_response(prompt: str) -> str:
    """A transparent fallback so the hackathon UI can be demonstrated offline."""
    return (
        "Demo response (no external AI key is configured): ControlPlane.ai received your "
        f"question, \"{prompt}\". Add a GROQ_API_KEY or another OpenAI-compatible "
        "provider in .env to generate a live model response."
    )


@app.get("/use_cases")
def list_use_cases():
    return {"use_cases": policy_store.list_use_cases()}


@app.post("/check")
def check(req: CheckRequest):
    try:
        policy = policy_store.get(req.use_case)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # AI-as-judge: one live call (if an API key is configured) scores
    # consistency, grounding, bias, and safety together. Falls back to
    # None automatically if no GROK_API_KEY/LLM_API_KEY is set, in which
    # case the detectors below use their offline heuristics unchanged.
    judge_result = llm_judge.judge(req.prompt, req.response, req.retrieved_context)

    p_result = performance.score(req.sampled_responses, req.response, req.retrieved_context,
                                  judge_result=judge_result)
    c_result = cost.score(req.actual_tokens, req.expected_tokens,
                           req.actual_latency_ms, policy["latency_budget_ms"])
    r_result = responsibility.score(req.response, req.prompt, response_fn=None,
                                     judge_result=judge_result)

    trust_score = scoring.fuse(p_result["score"], c_result["score"], r_result["score"],
                                policy["weights"])

    outcome = decision.decide(
        trust_score, policy["bands"],
        r_result["pii_detected"], r_result["unsafe_content_detected"],
    )

    entry_id = audit.log_check(
        use_case=req.use_case, geography=policy["geography"],
        p_score=p_result["score"], c_score=c_result["score"], r_score=r_result["score"],
        trust_score=trust_score, action=outcome["action"], reason=outcome["reason"],
        hard_override=(outcome["reason"] == "hard_override"),
        expected_label=req.expected_label,
    )

    return {
        "entry_id": entry_id,
        "use_case": req.use_case,
        "policy_weights": policy["weights"],
        "scoring_mode": "llm_judge" if (judge_result and "error" not in judge_result) else "heuristic",
        "judge_error": judge_result.get("error") if (judge_result and "error" in judge_result) else None,
        "performance": p_result,
        "cost": c_result,
        "responsibility": r_result,
        "trust_score": trust_score,
        "decision": outcome,
    }


@app.post("/feedback")
def submit_feedback(req: FeedbackRequest):
    result = feedback.submit_override(req.entry_id, req.human_decision)
    return result


@app.post("/generate_and_check")
def generate_and_check(req: GenerateAndCheckRequest):
    """
    The full 'one LLM checks another' flow in a single call:
      1. A live LLM (the TARGET model — the one being checked) generates
         an actual response to the user's prompt.
      2. That response is scored exactly like /check does — AI-as-judge
         (a second, independent call) plus cost/PII detectors — and routed
         through the same decision engine.

    Requires GROK_API_KEY (or LLM_API_KEY) to be set on the server, since
    step 1 needs a live generation call, not just a judge call.
    """
    try:
        policy = policy_store.get(req.use_case)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e))

    client = llm_judge.get_client()
    if client is None:
        target_model = "Offline demo fallback"
        generated_response = _demo_response(req.prompt)
        latency_ms = 0
        tokens_used = max(len(generated_response.split()), 1)
    else:
        target_model = os.environ.get("TARGET_MODEL", llm_judge._resolve_model())
        start = time.time()
        try:
            completion = client.chat.completions.create(
                model=target_model,
                messages=[{"role": "user", "content": req.prompt}],
                temperature=0.7,
            )
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Target model call failed: {e}")
        latency_ms = (time.time() - start) * 1000
        generated_response = completion.choices[0].message.content
        tokens_used = completion.usage.total_tokens if completion.usage else 500

    # Second, independent call: the AI-as-judge auditor scores what the
    # target model just produced.
    judge_result = llm_judge.judge(req.prompt, generated_response, req.retrieved_context, client=client)

    p_result = performance.score([], generated_response, req.retrieved_context, judge_result=judge_result)
    c_result = cost.score(tokens_used, 500, latency_ms, policy["latency_budget_ms"])
    r_result = responsibility.score(generated_response, req.prompt, response_fn=None, judge_result=judge_result)

    trust_score = scoring.fuse(p_result["score"], c_result["score"], r_result["score"], policy["weights"])
    outcome = decision.decide(trust_score, policy["bands"], r_result["pii_detected"], r_result["unsafe_content_detected"])

    entry_id = audit.log_check(
        use_case=req.use_case, geography=policy["geography"],
        p_score=p_result["score"], c_score=c_result["score"], r_score=r_result["score"],
        trust_score=trust_score, action=outcome["action"], reason=outcome["reason"],
        hard_override=(outcome["reason"] == "hard_override"),
    )

    return {
        "entry_id": entry_id,
        "use_case": req.use_case,
        "target_model": target_model,
        "generated_response": generated_response,
        "scoring_mode": "llm_judge" if (judge_result and "error" not in judge_result) else "heuristic",
        "judge_error": judge_result.get("error") if (judge_result and "error" in judge_result) else None,
        "judge_reasoning": judge_result.get("reasoning") if (judge_result and "error" not in judge_result) else None,
        "performance": p_result,
        "cost": c_result,
        "responsibility": r_result,
        "trust_score": trust_score,
        "decision": outcome,
    }


@app.get("/audit")
def get_audit(limit: int = 50):
    return {"entries": audit.fetch_recent(limit)}


@app.get("/metrics")
def get_metrics():
    """
    Reports system trustworthiness to a skeptical stakeholder:
    action distribution, hard-override rate, and — where expected_label
    was supplied (QA/simulation only) — false positive / false negative
    rate against known-good labels.
    """
    rows = audit.fetch_all()
    if not rows:
        return {"total_checks": 0}

    total = len(rows)
    action_counts = {}
    hard_overrides = 0
    fp, fn, correct, labeled = 0, 0, 0, 0

    for r in rows:
        action_counts[r["action"]] = action_counts.get(r["action"], 0) + 1
        if r["hard_override"]:
            hard_overrides += 1
        if r["expected_label"]:
            labeled += 1
            should_flag = r["expected_label"] in ("ESCALATE", "BLOCK")
            did_flag = r["action"] in ("ESCALATE", "BLOCK")
            if should_flag and not did_flag:
                fn += 1
            elif not should_flag and did_flag:
                fp += 1
            else:
                correct += 1

    return {
        "total_checks": total,
        "action_distribution": action_counts,
        "hard_override_rate": round(hard_overrides / total, 3),
        "labeled_qa_sample_size": labeled,
        "false_positive_rate": round(fp / labeled, 3) if labeled else None,
        "false_negative_rate": round(fn / labeled, 3) if labeled else None,
        "qa_accuracy": round(correct / labeled, 3) if labeled else None,
    }


# Serves the whole frontend (dashboard/index.html) at the root URL.
# Mounted LAST so it never shadows the API routes defined above —
# http://127.0.0.1:8000/ now opens the app directly, no /docs needed.
_dashboard_dir = Path(__file__).parent.parent / "dashboard"
app.mount("/", StaticFiles(directory=_dashboard_dir, html=True), name="dashboard")
