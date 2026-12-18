# NexaCart Intelligence

**Evidence-grounded retail support | Hybrid RAG | LLMOps | Streamlit**

**[Launch the live Streamlit demo](https://nexacart-intelligence-bhadra.streamlit.app/)** — the public deployment starts in credential-free BM25/extractive mode. Gemini and Langfuse are optional integrations for private/local configuration.

NexaCart Intelligence is an AI-assisted retail policy support application that helps customers and support teams understand returns, refunds, shipping, payments and exchanges using the policy that applies to their selected date and region.

Instead of letting an LLM invent a policy answer, NexaCart retrieves relevant policy records, checks that the required facts are complete and consistent, and displays exact source excerpts with policy IDs. If the model is unavailable, a verified local answer can still be provided.

> **Portfolio project:** A working demonstration with fictional retail policies. It does not access real orders, process refunds or make live customer-service decisions.

**At a glance:** 29/29 authored regression cases passed (previously 25/29); 42/42 automated tests passed; 100% Recall@3 on a 116-query synthetic retrieval benchmark. These are local development results, not production accuracy.

[Architecture](#system-architecture) · [Demo](#application-interface) · [Results](#evaluation-results) · [Run locally](#getting-started) · [Project structure](#project-structure)

## The problem

A conventional chatbot can give a plausible but incorrect answer when store policies change, retrieval misses a relevant document, or the LLM provider fails. In retail support, a confident wrong answer about a refund deadline can create a poor customer experience.

NexaCart addresses this with:

| Challenge | Implemented solution |
| --- | --- |
| Irrelevant search results | BM25 keyword search + MiniLM semantic search with FAISS, reciprocal rank fusion and optional cross-encoder reranking |
| Outdated policy answers | Effective-date and region-aware policy registry |
| Incomplete or conflicting rules | Required-fact planning, conflict detection, abstention and local human-review queue |
| Hallucinated citations | Gemini selects structured policy IDs; the application validates them and renders exact source text |
| LLM outages or invalid responses | Bounded retries and a complete, conflict-free local fallback |
| Limited visibility into failures | Langfuse traces and SQLite operational events, plus repeatable benchmark scripts |

## Application interface

### Support chat

![NexaCart support chat with real Gemini response and hybrid retrieval](reports/reliability_ui.png)

The screenshot shows an actual execution with Gemini, BM25 + FAISS retrieval and cross-encoder reranking enabled.

### Evaluation and observability

![NexaCart retrieval benchmark and Langfuse authentication dashboard](reports/reliability_metrics.png)

The interface also includes return eligibility, a policy registry and a local review queue.

## System architecture

### 1. End-to-end RAG request flow

```mermaid
flowchart TD
    U["Customer or support agent"] --> UI["Streamlit UI<br/>Question, effective date, region"]
    UI --> P["Risk guards + required-fact planner<br/>Scoped conversation context"]
    P --> Q{"Supported and safe topic?"}
    Q -->|No| X["Clarify, abstain or escalate"]
    Q -->|Yes| R["Retrieve relevant active policies"]
    D[("Versioned JSON policy registry")] --> A["Filter by date and region"]
    A --> R
    R --> B["BM25 keyword ranking"]
    R --> V["MiniLM embeddings + FAISS"]
    B --> F["Reciprocal rank fusion"]
    V --> F
    F --> CE["Optional cross-encoder reranking"]
    CE --> G["Required-fact coverage + conflict check"]
    A --> G
    G --> C{"Complete and consistent?"}
    C -->|No| X
    C -->|Yes| M{"Response routing"}
    M -->|Gemini mode| L["Gemini structured policy-ID selection<br/>Bounded transient-error retries"]
    L --> E{"IDs valid and complete?"}
    E -->|Yes| S["Render exact policy excerpts"]
    E -->|No or provider unavailable| FB["Verified local policy fallback"]
    M -->|Offline or simple auto route| FB
    FB --> S
    S --> UI2["Answer + citations + route"]
    X --> UI2
    X -. Escalations .-> H[("Local review records")]
    UI2 --> DB[("SQLite operational events")]
    UI2 -. Optional metadata traces .-> LF["Langfuse"]
    DB --> DASH["Evaluation and metrics dashboard"]
    LF --> OBS["Cloud trace inspection"]
```

If semantic retrieval is disabled or fails to initialize, the app uses BM25. The structured planner can also recover missing required facts directly from the active registry. The cross-encoder is optional; it reranks the admitted candidates rather than searching the entire corpus.

### 2. How the architecture works, in simple words

1. **Understand the question.** The application identifies the relevant policy topics using a conservative rule-based planner. Unsafe or unsupported requests are clarified, rejected or escalated.
2. **Select the correct policy version.** Only records effective for the chosen date and region are considered.
3. **Search twice.** BM25 finds matching words, while MiniLM converts text into vectors so FAISS can find similar meanings.
4. **Combine and rerank.** Reciprocal rank fusion combines the two rankings. An optional cross-encoder compares the question and candidate passages more closely.
5. **Check coverage.** The application makes sure every required policy fact is available and checks for contradictory active rules.
6. **Route the answer.** In Gemini mode, the model returns policy IDs rather than unrestricted factual prose. The application validates those IDs. An offline or fallback route uses the same authoritative policy records directly.
7. **Show evidence and monitor.** The UI presents exact policy excerpts, citation IDs and the response route. SQLite records local operational metrics, and optional Langfuse tracing records metadata about the request.

The key design decision is that **Gemini selects evidence; the application controls the factual text shown to the user**. This limits fabricated citations and unsupported policy claims, but does not guarantee that the planner understands every possible question.

### 3. Return eligibility — separate deterministic workflow

```mermaid
flowchart LR
    F["Return form<br/>Delivery age, category, condition,<br/>packaging, proof, defect flag"] --> R["Version-aware rule engine"]
    P[("Active policy registry")] --> R
    R --> O{"Rule outcome"}
    O --> A["Eligible"]
    O --> B["Ineligible"]
    O --> C["Requires review"]
```

This feature applies local business rules rather than asking an LLM to approve a return. It does not verify a real order or issue money.

## Example: one question through the system

**Customer:** How long does a refund take after my return has been approved, including the bank posting time?

| Stage | What happens |
| --- | --- |
| Intent planning | Identify both refund initiation and bank posting as required facts |
| Policy retrieval | Find the appropriate active refund policies |
| Evidence validation | Check both required policy IDs and confirm there is no active conflict |
| Response | Show the policy excerpts: initiation within 3 business days after receipt and approval, then an additional 5–7 business days for bank processing |
| Monitoring | Record response route, latency, tokens and evidence-verification status |

These timelines are fictional demo policy values, not guarantees for a real retailer.

## Technology stack

| Layer | Technology and purpose |
| --- | --- |
| Application | Python 3.12, Streamlit — interactive support and metrics UI |
| Lexical retrieval | Custom BM25 — keyword relevance |
| Semantic retrieval | Sentence Transformers (all-MiniLM-L6-v2), FAISS IndexFlatIP — normalized embedding similarity |
| Rank fusion | Reciprocal Rank Fusion (RRF) — combines keyword and semantic rankings |
| Reranking | MS MARCO MiniLM cross-encoder — optional query–passage scoring |
| LLM | Google Gemini SDK, configurable model (default: Gemini 2.5 Flash) — structured evidence selection |
| Guardrails | Python fact planner, policy registry and JSON/ID verification |
| LLMOps | Langfuse SDK v5, SQLite — traces, route/latency/token events and local reviews |
| Data | JSON policy records and authored benchmark fixtures |
| Testing and packaging | pytest, Streamlit AppTest, Dockerfile and Docker Compose configuration |

## Evaluation results

The following results were obtained in the documented local execution on **18 December 2026**.

### End-to-end reliability

| Metric | Previous version | Improved version |
| --- | ---: | ---: |
| Regression prompts | 29 | 29 |
| Passed | 25 | 29 |
| Partial | 1 | 0 |
| Failed | 3 | 0 |
| Strict pass rate | 86.21% | **100%** |

The improved run comprised 18 live Gemini selections, 2 local extractive answers, 4 abstentions and 5 escalations. A correct refusal or escalation counts as a pass when that is the expected behavior. Two live requests recovered on retry. The automated test suite also passed **42/42**, and 15 additional authored hybrid-mode checks passed after fixing a multi-topic coverage gap.

### Retrieval benchmark

116 synthetic queries (104 answerable, 12 unanswerable), evaluated on the same policy corpus:

| Retrieval strategy | Recall@3 | Top-1 | MRR@3 |
| --- | ---: | ---: | ---: |
| Word overlap | 75.96% | 58.65% | 0.665 |
| Prior vector-only design | 92.31% | 81.73% | 0.870 |
| BM25 | 99.04% | 88.46% | 0.933 |
| BM25 + FAISS (RRF) | 100% | 92.31% | 0.962 |
| Hybrid + cross-encoder | **100%** | **96.15%** | **0.981** |

- **Recall@3:** how often the expected policy fact appears among the first three results.
- **Top-1:** how often it is ranked first.
- **MRR@3:** rewards ranking the expected result closer to the top.
- Median warm hybrid + cross-encoder retrieval time was 44.18 ms; median end-to-end latency across the 29-prompt run was about 3.31 seconds.
- Hybrid raw retrieval rejected 83.33% of unknown queries. Final answer guards are a separate safety layer.

**Evaluation scope:** The cases are synthetic, small and used during development. The regression result incorporates a corrected pilot-region test harness. These figures are not independent production accuracy, business ROI or a guarantee of zero hallucinations.

**Evidence:** [Execution report](reports/RELIABILITY_VERIFICATION.md) · [Retrieval data](reports/benchmark.json) · [Prompt results](reports/reliability_evaluation.json) · [Additional hybrid tests](reports/extra_hybrid_cases.json)

## Getting started

### Prerequisites

Python 3.12, Git, and internet access for the first model download and optional Gemini/Langfuse requests. The models run on CPU. A GPU is not required.

### Windows PowerShell

```powershell
git clone https://github.com/SubhadeepBhadra/NexaCart-Intelligence.git
cd NexaCart-Intelligence
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.9.1+cpu --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### macOS / Linux

```bash
git clone https://github.com/SubhadeepBhadra/NexaCart-Intelligence.git
cd NexaCart-Intelligence
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

### Configure credentials locally

Edit the local `.env` file beside `app.py`. The committed [`.env.example`](.env.example) contains placeholders, not API keys.

```dotenv
GEMINI_API=
GEMINI_MODEL=gemini-2.5-flash
NEXACART_SEMANTIC=1

# Optional cloud tracing:
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
NEXACART_LANGFUSE=1
NEXACART_MANAGED_PROMPT=0
```

Use the endpoint for your actual Langfuse project region. `LANGFUSE_HOST` is also supported; a nonempty `LANGFUSE_BASE_URL` takes priority. Never commit `.env`. It is read server-side and no API-key input is shown in the UI.

### Launch Streamlit

Windows:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

macOS / Linux (activated environment):

```bash
python -m streamlit run app.py
```

Open **http://localhost:8501**.

For a smaller offline demo, install `requirements-demo.txt` instead, set `NEXACART_SEMANTIC=0` in `.env`, and choose **Offline excerpts** in the sidebar. Gemini credentials are not required for this mode.

Docker configuration is included (`docker compose up --build` after creating `.env`); the Docker image was not built or validated in the documented run.

## Try the live demo locally

| Scenario | What to try | Expected behavior |
| --- | --- | --- |
| Refund evidence | Ask the two-stage refund question above in India | Both policy excerpts and references |
| Follow-up | Ask when a refund is initiated, then how long after that | Bank processing evidence, within the same date and region |
| Versioning | Ask the return deadline with dates 2025-12-31 and 2026-12-18 | 15-day and 30-day policy versions, respectively |
| Conflicting policies | Select Pilot (conflict demo), date 2026-01-01 or later, and ask about standard shipping | Escalation with conflicting active versions |
| Unsupported query | Ask about same-day delivery guarantees | Abstention instead of an unsupported guarantee |
| Return form | Compare standard eligible items at 30 and 31 days on 2026-12-18 | Different eligibility outcomes |

## LLMOps and observability

Langfuse is optional; the application continues to record local SQLite events if cloud tracing is unavailable.

- The dashboard shows response routes, latency, provider tokens, policy IDs and evidence-verification status.
- Individual generation attempts, retrieved references, conflict checks and verification outcomes can be inspected in Langfuse.
- Open **Evaluation & metrics → Check Langfuse credentials**, ask a synthetic question, and use **Flush queued trace events** and **Verify latest cloud trace**.
- Langfuse authentication and readback of three observations for one actual UI trace succeeded. Some exporter batches timed out, so delivery of all traces was not established.
- The Langfuse SDK v5.3.0 requires Langfuse Cloud or a compatible v4 server. Optional managed prompts can be enabled with `NEXACART_MANAGED_PROMPT=1`; create the text prompt `nexacart-evidence-id-selector` using `ID_PROMPT_INSTRUCTIONS` in [`nexacart/evidence.py`](nexacart/evidence.py). Publish the selected label (default `production`). Local instructions are used if remote lookup fails.

Raw prompts are not deliberately included in Langfuse observations or stored in SQLite. Live Gemini requests do send the question and selected fictional policy passages to the provider. Chat history remains in Streamlit session state.

## Project structure

```text
NexaCart-Intelligence/
├── app.py                      # Streamlit application
├── nexacart/
│   ├── policies.py              # Policy versions, scope and conflicts
│   ├── intent.py                # Required-fact planning and follow-ups
│   ├── retrieval.py             # BM25, FAISS, rank fusion, reranking
│   ├── engine.py                # Answer routing and orchestration
│   ├── evidence.py              # Structured policy-ID validation
│   ├── reliability.py            # Provider retry logic
│   ├── decisions.py              # Deterministic return eligibility
│   ├── telemetry.py              # Langfuse integration
│   └── store.py                  # Local events and review records
├── data/                        # Fictional policies and test fixtures
├── tests/                       # Unit, integration and AppTest checks
├── reports/                     # Executed results and UI screenshots
├── benchmark.py                 # Comparative retrieval benchmark
├── evaluate_prompts.py           # 29-prompt regression suite
├── evaluate_hybrid_cases.py      # Additional hybrid-mode checks
├── .streamlit/config.toml
├── .env.example
├── requirements.txt
├── requirements-demo.txt
├── Dockerfile
├── docker-compose.yml
└── PROVENANCE.md
```

### Reproduce the evaluations

With the project virtual environment activated (on Windows, use `.\.venv\Scripts\python.exe` in place of `python` if not activated):

```bash
python -m pytest -q
python benchmark.py --semantic --rerank
python evaluate_hybrid_cases.py
python evaluate_prompts.py
```

The semantic evaluations may download models on the first run. The prompt evaluation can make live Gemini requests when credentials are present; provider availability, latency and token consumption can vary.

## Limitations and next steps

This is a reliability-focused portfolio demo, not a production service. The planner is rule-based; multilingual coverage uses limited Hindi/Bengali aliases; the local review queue does not connect to a real support desk. Production use would require authentication, role-based access, abuse/rate limiting, independent evaluation on real customer questions, and verified monitoring delivery.

**Provenance:** This project is AI-assisted and uses standard retrieval methods; it is not a claim of an original retrieval algorithm. See [PROVENANCE.md](PROVENANCE.md) for the implementation history, inspiration, authorship and licensing caveats.

---

**Portfolio owner:** [Subhadeep Bhadra](https://github.com/SubhadeepBhadra)  
**Focus:** Generative AI · Retrieval-Augmented Generation · AI reliability · LLMOps
