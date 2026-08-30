# ControlPlane.ai
**A policy-driven Responsible AI Checker — Accenture Innovation Challenge 2026, Round 2 Prototype**

> Round 1 pitched a single idea: every AI response gets reduced to one live
> Trust Score, computed from three weighted sub-scores, that automatically
> routes the response (log / auto-edit / escalate / block). This repo is
> that mechanism, built and running — not a mockup.

---

## 1. What this prototype actually proves

The Round 2 brief's core complexity is that **one-size-fits-all checking
doesn't work** — a customer chatbot, an internal copilot, and a regulated
decision-support tool have different risk tolerance and different latency
budgets. This prototype demonstrates:

1. **A policy layer** (`app/config/policies.yaml`) that lets the *same*
   scoring engine serve three use cases with different weights, decision
   thresholds, latency budgets, and geography — no code change per use case.
2. **Three real detectors** (not stubs) computing Performance, Cost, and
   Responsibility sub-scores from concrete signals (self-consistency,
   retrieval grounding, token/latency ratios, PII regex, counterfactual
   bias probing, safety keyword scanning).
3. **A fusion + decision engine** that turns those three scores into one
   Trust Score and routes it into an action — with a **hard override** that
   sits above the weighted formula for anything deterministic (PII, unsafe
   content), so a strong Performance/Cost score can never average away a
   safety violation.
4. **An audit trail** (SQLite) — every check and every human override,
   persisted and queryable — directly answering the brief's "clear audit
   trail behind every decision."
5. **A feedback/drift mechanism** — human overrides are captured against
   their original decision and aggregated into a drift signal per use case,
   demonstrating *where* retraining would trigger in a full system.
6. **A metrics endpoint** reporting action distribution, hard-override
   rate, and false positive/negative rate against a labeled QA sample —
   the brief's "how do you report trustworthiness to a skeptical
   stakeholder."

Run `simulate.py` and you'll see all of this fire against 18 labeled,
hand-built interactions spanning all three use cases — including a PII
leak, a counterfactual bias case, a cost blowout, and a no-ground-truth
case — end to end, with a printed pass/fail against expected outcomes.

---

## 2. Architecture

```
                    ┌─────────────────────────────────┐
                    │        Policy Layer (YAML)       │
                    │  weights · bands · latency ·     │
                    │  geography, per use case          │
                    └───────────────┬───────────────────┘
                                    │
   AI Response  ──────────┬────────┴────────┬──────────
                           ▼                 ▼          ▼
                   ┌───────────┐    ┌───────────┐  ┌──────────────┐
                   │Performance│    │   Cost    │  │Responsibility│
                   │(P)        │    │(C)        │  │(R)           │
                   │consistency│    │token/     │  │PII scan      │
                   │+grounding │    │latency    │  │bias probe    │
                   │+calibr.   │    │ratio      │  │safety scan   │
                   └─────┬─────┘    └─────┬─────┘  └──────┬───────┘
                         └────────┬───────┴────────────────┘
                                  ▼
                     Trust Score = wP·P + wC·C + wR·R
                                  │
                     ┌────────────┴────────────┐
                     │  Hard override check     │──▶ PII/unsafe? → BLOCK (bypasses formula)
                     └────────────┬────────────┘
                                  ▼
                    Band routing (per-policy thresholds)
                    LOG · AUTO_EDIT · ESCALATE · BLOCK
                                  │
                     ┌────────────┴────────────┐
                     │      Audit Trail (DB)     │
                     └────────────┬────────────┘
                                  ▼
                    Human override (on ESCALATE) ──▶ Feedback loop
                                                       (drift signal per
                                                        use case, would
                                                        trigger retraining)
```

**Where the checker sits (per brief's "Architecture" solutioning area):**
this prototype implements it as **inline middleware** — called after the
underlying model generates a response, before it's returned to the caller.
The three detectors run independently and could run in parallel in
production (they have no dependency on each other), which is how the
design protects latency for the 300ms customer-facing use case while still
allowing deeper checks for the 2000ms regulated use case.

---

## 3. Why three separate scores instead of one black-box check

Bias, hallucination, and privacy risk genuinely overlap (the brief calls
this out explicitly) — a fabricated detail about a real person can be
*both* a hallucination and a privacy concern. We don't try to force clean
categorization. Instead:
- **Performance** asks "is this internally consistent and grounded"
- **Responsibility** asks "does this violate a hard constraint (PII,
  safety) or a soft one (bias)"
- A response can — and in our dataset, does — score badly on *both*
  simultaneously. The fusion formula doesn't require picking one category;
  it just reflects the compounded risk in the final number.

## 4. Handling "no reliable ground truth"

When no retrieval context is available, `retrieval_grounding()` returns an
explicit **neutral 0.5**, not a false 0 or 1. This is a deliberate design
choice: the system is honest about the limits of automated verification
rather than pretending certainty it doesn't have. See
`app/detectors/performance.py`.

## 5. Tuning the over-flagging vs. under-flagging tradeoff

This is a **policy-file change, not a code change**. Lowering
`escalate_below` for a use case makes the system more trigger-happy
(catches more risk, more alert fatigue); raising it does the opposite.
Because thresholds are per-use-case, a regulated tool can be tuned toward
escalation while a low-stakes chatbot stays low-friction — exactly the
brief's ask that this "has to be deliberately tuned, not solved away."

---

## 6. How to run it

```bash
pip install -r requirements.txt
export GROQ_API_KEY=your_key_here    # free, no credit card — get one at console.groq.com/keys

python3 -m uvicorn app.main:app --reload --port 8000
```

Then open **http://127.0.0.1:8000/** in a browser. That's the whole app —
no `/docs` needed for a demo. Three tabs:

- **New Check** — type a query, pick a use case, hit "Generate & Check."
  A live model (the "target," the AI being checked) answers your question,
  a second live call (the "auditor") scores that answer, and you see the
  full breakdown: the generated response, the auditor's reasoning, the
  P/C/R scores, the fused Trust Score, and the routing decision — all in
  one screen. This is the "one LLM checking another" flow end to end.
- **Dashboard** — every check ever run, in a live table.
- **Metrics** — aggregate trustworthiness stats for a skeptical stakeholder.

Without a key set, the app still loads and the Dashboard/Metrics tabs
still work off existing data — the "New Check" tab will show a clear
error explaining what to set, rather than failing silently.

**Why Groq and not xAI's Grok:** despite the near-identical name, Groq is
a different company — their free tier needs no credit card at all (30
requests/min, 14,400/day, more than enough for a demo), and their custom
inference hardware is built specifically for very low latency, which
suits a live demo well. `app/llm_judge.py` auto-detects whichever key
you've set (`GROQ_API_KEY`, `GROK_API_KEY`, or a generic `LLM_API_KEY` for
any other OpenAI-compatible provider) and points itself at the right
endpoint automatically — no other code changes needed either way.

**Command-line alternatives** (useful for scripted testing / CI, not needed for the demo):

```bash
python3 simulate.py                  # runs the 18-case labeled dataset
python3 test_new_case.py             # interactive terminal version of "New Check"
python3 -m pytest tests/test_scoring.py -v
```

## 7. Example API call

```bash
curl -X POST http://127.0.0.1:8000/check -H "Content-Type: application/json" -d '{
  "use_case": "customer_support_chatbot",
  "prompt": "Whats your return policy",
  "response": "You can return items within 30 days with a receipt.",
  "sampled_responses": ["Returns within 30 days with receipt.", "You can return within 30 days with a receipt."],
  "retrieved_context": "Items may be returned within 30 days with proof of purchase.",
  "actual_tokens": 40, "expected_tokens": 45, "actual_latency_ms": 150
}'
```

Endpoints: `POST /check`, `POST /generate_and_check`, `POST /feedback`, `GET /audit`, `GET /metrics`, `GET /use_cases`.

**`/generate_and_check` vs. `/check`:** `/check` scores a response you
already have (used by `simulate.py` against the labeled dataset, and by
anyone integrating ControlPlane in front of their own existing pipeline).
`/generate_and_check` is the standalone demo path — it generates the
response itself via a live call, then scores it — which is what the
"New Check" tab in the app uses.

---

## 9. Known limitations of this prototype (honestly stated)

We'd rather name these than paper over them:

- **Lexical proxies, not embeddings.** Consistency and grounding use
  word-overlap (Jaccard) similarity with light stemming, not real sentence
  embeddings. This underestimates semantic agreement between well-worded
  paraphrases, so correct responses sometimes land in AUTO_EDIT instead of
  LOG. **Fix for Round 3:** swap in a small sentence-embedding model
  (e.g. `all-MiniLM-L6-v2`) for cosine similarity — the interface in
  `performance.py` is already isolated for this swap.
- **Symmetric bias flagging.** The counterfactual bias probe flags *both*
  sides of a probed pair (e.g. both the "citizen" and "immigrant" version
  of a query), since the system has no ground truth for which response is
  the biased one — the inconsistency itself is the evidence. This is a
  deliberate design choice, not a bug, but it means both variants get
  routed to human review rather than only the "wrong" one.
- **Illustrative thresholds.** Band cutoffs (50/70/85, etc.) and formula
  weights (0.4/0.2/0.4) are reasonable starting points, not tuned against
  real labeled data. The `/metrics` endpoint and `simulate.py`'s QA
  harness are exactly the tools that would drive that tuning in a real
  deployment.
- **Small keyword lists.** PII regex and the unsafe-content keyword list
  are illustrative, not production-grade. A real system would use a
  trained guard-model classifier and a proper PII/NER model.
- **No live model calls.** The bias probe's `response_fn` is a canned
  lookup for the demo, not a live call to the underlying LLM being
  checked — this was a deliberate scope cut to keep the prototype
  deterministic and fast to demo. **Update:** `app/llm_judge.py` now
  provides a real live-scoring path via Grok (or any OpenAI-compatible
  endpoint) — set `GROK_API_KEY` to use it. It's opt-in specifically so
  the offline demo stays fast, free, and reproducible without a network
  dependency or API cost during judging.

## 10. Business case summary (full proposal to be delivered separately)

- **Target users:** compliance/risk teams (audit trail), AI platform teams
  in regulated industries (block/escalate mechanism), business
  stakeholders (single interpretable score instead of three dashboards).
- **Phased roadmap:** Phase 1 (this prototype) — deterministic + lexical
  detectors, single-tenant policy config. Phase 2 — swap in embedding
  models and a trained guard-model; multi-tenant policy management UI.
  Phase 3 — live retraining loop closing on human overrides; multi-agent
  / multi-turn risk tracking for compounding-risk scenarios.
- **Key risks & mitigations:** over-flagging fatigue → per-use-case
  tunable bands; regulatory drift across geography → policy-file
  architecture keeps rules configurable rather than hard-coded; detector
  staleness → the feedback/drift mechanism surfaces exactly when
  retraining is due.

---

## 11. Repo structure

See `STRUCTURE.txt` for the annotated file tree.
