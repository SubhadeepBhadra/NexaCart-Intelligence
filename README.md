# NexaCart Intelligence
An evidence-first retail policy support demo. It is a separately implemented
successor to the earlier NexaCart portfolio project, not a deployment or a
claim of a novel algorithm. All store rules are fictional and local.

## Install and run (Windows, Python 3.12)
From the extracted NexaCart_Intelligence directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.9.1+cpu --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Restore your original .env or edit it locally. Do not commit credentials.
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://localhost:8501. Existing .env may be used instead of creating one.
Its secrets are read only server-side and never exposed as UI inputs. The
first semantic/cross-encoder model load needs Hugging Face access; on a
machine with cached models it can run without Hugging Face network access.
Gemini needs internet/provider access. For a lightweight demo install
requirements-demo.txt, set NEXACART_SEMANTIC=0, and select Offline excerpts.
The supplied archive does not bundle secrets, model weights or dependencies.

## What is different from the previous project?

- **Hybrid rank fusion:** BM25 and normalized MiniLM embeddings in FAISS;
  reciprocal rank fusion over guarded candidates. Optional MS MARCO
  MiniLM cross-encoder reranker.
- **Policy versions:** inclusive effective dates, region-aware rules,
  structured fact values, active-conflict detection. The pilot region
  deliberately has an incompatible standard delivery rule for testing.
- **Fact-aware retrieval and exact evidence gate:** a conservative domain
  planner identifies all required policy facts. Gemini selects IDs via a JSON
  schema; the app renders exact authoritative passages from the active registry.
  Missing, extra, or invented IDs cannot be displayed as evidence.
- **Reliability:** transient provider errors get up to three attempts with
  bounded backoff. Missing credentials, provider failure or invalid selection
  uses a complete, conflict-free local answer when available; otherwise the app
  abstains or escalates. No external action is taken. Semantic model load
  failures fall back to BM25. The domain rules can miss novel phrasing.
- **Scoped follow-ups:** explicit dependent follow-ups can reuse the preceding
  verified topic, only within the same policy date and region. Ambiguous or
  unsupported topics receive clarification or abstention.
- **Return eligibility:** rules-based assessment using dates, category,
  condition, packaging, proof and defect flag. No real order access or
  automatic payment/refund execution.
- **Review queue:** escalation creates a local SQLite review record
  automatically; an abstention can be escalated by the user. Reviewers can
  mark tickets closed. No external ticket delivery or roles/auth.
- **Operations:** local event dashboard for route, latency, token usage,
  retrieved references, and verified evidence. No raw prompts stored in the
  SQLite database; the active chat remains in Streamlit session state.
  Live requests send the question and candidate passages to Gemini.
- **Limited multilingual input:** curated Hindi/Bengali keyword aliases and
  localized notices. Exact source excerpts stay English. This is not broad
  multilingual translation or evaluation.
- **Benchmark:** 116 synthetic authored queries and a reproducible comparative
  retrieval evaluation replacing the inherited evaluator. No claim of
  LLM answer accuracy or business ROI is made.

## Architecture

```text
Question + as-of date + region
   -> load active policy revisions
   -> text normalization / limited language aliases
   -> BM25 + MiniLM / FAISS -> reciprocal rank fusion
   -> optional cross-encoder rerank
   -> risk guards + required-fact planning + active conflict checks
   -> complete active policy IDs -> Gemini ID selection (bounded retry)
   -> verified IDs or policy-backed local fallback
   -> exact source excerpts | abstention | local human review queue
   -> SQLite operational event + Streamlit dashboard
   -> optional Langfuse trace, retrieval/generation/verification spans and scores
Return form -> deterministic rule engine -> eligible / ineligible / review
```

## Demo walkthrough
1. Ask about approved refunds in India with today's date. Switch Gemini
   evidence selection on if you want a real API response.
2. Switch to Pilot (conflict demo), date 2026-01-01 or later, then ask
   "How long does standard shipping take?". Observe competing rules and the
   review queue. Switch back to India to restore normal policy context.
3. Return eligibility: evaluate a standard item at 30 vs 31 days on
   2026-12-18. Switch date to 2025-12-31 to see the earlier 15-day rule.
4. Ask an unrelated question or a sensitive order action; observe either
   abstention or human review. Some out-of-scope questions still retrieve
   loosely related passages; exact quote validation is not an answer-quality
   guarantee.
5. Open Evaluation & metrics to view the included benchmark and local events.

## Reproduce tests and benchmarks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe benchmark.py --semantic --rerank
# Optional: makes real Gemini requests when configured
.\.venv\Scripts\python.exe evaluate_prompts.py
```

The benchmark compares word-overlap baseline, BM25, a reproduction of the
previous vector-only retrieval design on the **same corpus**, BM25+FAISS
fusion, and cross-encoder reranking. Recall@3 and top-one are over answerable
cases; MRR@3 uses their reciprocal rank. Unknown rejection is the fraction
of unanswerable queries that yielded no candidate, not a final answer metric.
Thresholds and synthetic corpus are authored for demonstration, not tuned
against a blind real-world dataset. Latency measures warm retrieval on the
test machine, not end-to-end provider or model startup latency.
See reports/benchmark.json for every query and retrieved fact.
The separate reports/reliability_evaluation.json compares the same 29 prompt
regression cases through Streamlit, with explicit route and exact evidence checks.
See reports/RELIABILITY_VERIFICATION.md for results and limitations.

## Deployment and limitations

Dockerfile and Compose are supplied but the Docker image was not built.
The review database is a local demo, not a multi-tenant production support
system. It has no auth, accounts, audit-signing, order integrations,
real human hand-off. Optional cloud observability is not production monitoring by itself. Do not expose this app publicly with
your Gemini credentials before adding authentication, rate limits and abuse
management. No external orders, refunds, tickets or personal data are accessed.
Potential publication/licensing questions remain; see PROVENANCE.md.

## Optional Langfuse observability

The app uses the Langfuse Python SDK v5 (tested with 5.3.0; requires Langfuse Cloud or server v4) and local SQLite
side by side. If upgrading an existing installation, reinstall requirements.
Place your original .env beside app.py. Both LANGFUSE_BASE_URL and your earlier
LANGFUSE_HOST variable are supported; BASE_URL takes precedence when nonempty.
Use the HTTPS URL for your actual Langfuse project region. Example:

```env
GEMINI_API=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
NEXACART_LANGFUSE=1
NEXACART_MANAGED_PROMPT=0
```

- Restart Streamlit after editing .env. No API-key input is shown.
- Open Evaluation & metrics and click Check Langfuse credentials. Configured
  means an SDK client was created, not that delivery was confirmed.
- Ask a synthetic policy question, then click Flush queued trace events. In
  your Langfuse project look for `nexacart-support` in Tracing and match the
  trace ID displayed in chat and the local operational event table. The
  SDK exports asynchronously; flushing is not proof of cloud acceptance.
  Click Verify latest cloud trace for an independent observation-count check.
- Inspect child observations for retrieved reference IDs and scores, active
  conflicts, Gemini generation (when selected), and exact quote validation.
  Model name and available input/output/total token usage are sent. Langfuse
  can estimate costs when its model pricing matches; costs are not verified
  billing data. The boolean scores indicate exact evidence verification and
  escalation, not overall answer accuracy.
- Prompt instructions are versioned locally as evidence-id-selector-v2. For
  optional centralized prompt management, create a text prompt named
  `nexacart-evidence-id-selector` in your Langfuse project, using the static
  instructions in nexacart/evidence.py (ID_PROMPT_INSTRUCTIONS); publish the
  production label or set NEXACART_PROMPT_LABEL. Set NEXACART_MANAGED_PROMPT=1
  and restart. The selected prompt version is linked to the generation; if
  remote lookup fails, the local instructions are used. Do not include customer
  data, keys or placeholders for raw user questions in the managed prompt.

Privacy: no raw questions, generation prompts, model text, policy passage text
or exception messages are deliberately included in Langfuse observations. Only
metadata (including policy identifiers, route, timings, tokens and scores) is
exported. Gemini still receives questions and selected fictional policy text
when invoked. The default enables tracing when credentials are present; set
NEXACART_LANGFUSE=0 to disable it. Keep credentials out of Git and archives.
SDK errors do not block local RAG or SQLite. The project does not automatically
create remote prompts or provision cloud infrastructure.

Historical observability verification: reports/LANGFUSE_VERIFICATION.md.
Current reliability verification: reports/RELIABILITY_VERIFICATION.md.
