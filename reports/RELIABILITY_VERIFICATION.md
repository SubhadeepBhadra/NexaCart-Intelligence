# NexaCart reliability revision — actual execution results

Executed on 18 December 2026 using the supplied local .env (not distributed).
The demo uses fictional policies, a small structured corpus and authored tests.

## End-to-end regression: real Streamlit AppTest

| Version | Pass | Partial | Fail |
|---|---:|---:|---:|
| Previous BM25 | 25 | 1 | 3 |
| Improved BM25 | 29 | 0 | 0 |

The same 29 prompts and required policy references were checked individually.
A verified complete policy-backed fallback is an acceptable answer under the
rubric; it must use exactly the expected active evidence. The old results were
retained as the comparison baseline. All three previously failed answerable
questions now returned real validated Gemini selections. Previously partial UPI
answer now includes only the payment-method policy.
Correct counts: 18 live Gemini selections, 2 offline extractive answers,
4 abstentions, and 5 escalations including the deliberate pilot conflict.
Two live requests (cases 10 and 12) recovered on attempt 2. No answer in this
run needed the final fallback; simulated 503 exhaustion/malformed IDs tested it.
Median end-to-end answer latency was 3305.32 ms across all 29, including
instant local safe routes. The actual provider-specific timings vary.

Harness audit: first execution incorrectly used the first selectbox (a return
form widget) rather than Policy scope. Case 27 therefore ran in India instead
of pilot and failed its expected conflict check. Re-ran that case with the
correct scope and checked both active conflicting revisions and escalation.
The original failed result is preserved in reliability_evaluation.json.
All other cases requested India; historical dated answers returned correct
older revisions. The packaged evaluate_prompts.py selects scope by label
and asserts actual date and region.

## Additional execution

- 42 automated tests passed (one pytest dependency deprecation warning).
- Full 116-query synthetic retrieval benchmark rerun with actual MiniLM,
  FAISS and cross-encoder: Recall@3 100%, top-1 96.15%, MRR@3 0.981
  for hybrid + cross-encoder. Raw retrieval unknown rejection 83.33%.
  This is not end-to-end answer accuracy. See benchmark.json for all methods.
- 15 additional authored hybrid + cross-encoder offline engine questions:
  initial 14/15; discovered a combined shipping/return coverage gap, fixed
  and reran to 15/15. These are development tests, not untouched holdout.
- AppTest follow-up: refund initiation -> bank timing succeeded, changing
  effective date blocked stale context.
- Real Chromium / Streamlit localhost UI (port 8505): actual Gemini answer
  with both refund references, real hybrid + cross-encoder enabled,
  12.34 s, 247 provider tokens, one attempt. Screenshot was captured
  during the regression run before the additional multi-topic fix.
- Langfuse SDK configured; all 29 requests had a locally generated trace ID.
  Independent cloud authentication returned True and the UI trace readback
  returned 3 observations. Some exporter batches logged timeouts; full delivery
  of all traces/spans is not established. The local SQLite events continued.

## Limitations

The same regression set informed improvements. The 100% score is a regression
result, not production accuracy. The fact planner is rule-based, has limited
Hindi/Bengali aliases, and may abstain or misclassify unseen phrasings. Gemini
selects policy IDs rather than free-form generated text; excerpts are
authoritative for this fictional registry, not independent factual verification.
The app cannot access actual orders or execute transactions. No secrets,
local database, model weights or installed dependencies are distributed.
