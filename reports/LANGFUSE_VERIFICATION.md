# Langfuse upgrade verification — 18 December 2026

## New and modified files
- New: nexacart/telemetry.py, tests/test_telemetry.py, tests/test_langfuse_sdk.py,
  reports/LANGFUSE_VERIFICATION.md.
- Modified: app.py, nexacart/engine.py, nexacart/evidence.py, nexacart/store.py,
  tests/test_ui.py, requirements files, .env.example, README.md, PROVENANCE.md.
- Original uploaded source files remain separate; the other files from
  NexaCart Intelligence are unchanged. Earlier reports and screenshots describe
  the pre-Langfuse version.

## Actual checks
- Installed Langfuse 5.3.0; moved from SDK 3.15.0 after the previous cloud
  trace read API returned HTTP 410 (deprecated).
- 30 automated tests passed, including real Streamlit AppTest, existing SQLite
  database migration, disabled/missing credentials, managed-prompt fallback,
  failure isolation, metadata privacy and cloud readback helper.
- An actual Langfuse SDK exported OTLP protobuf to a disposable local HTTP
  receiver. All five expected observations shared one trace ID: support chain,
  retrieval, policy conflicts, generation and exact-evidence evaluator.
  Ingestion also received the verification score. Raw query and policy text
  were absent from test payloads.
- Fresh Streamlit AppTest with the supplied Gemini credentials and BM25
  retrieval: no UI exceptions; refund query generated validated exact policy
  evidence with 245 provider tokens.
- Cloud project access succeeded on retry. Earlier authentication attempts
  failed intermittently. With SDK 5.3.0, real Gemini call returned verified
  evidence (245 tokens); a real Langfuse Cloud query returned two observations
  (policy-retrieval and active-policy-conflicts) from its generated trace.
  The first readback test did not confirm all observations before timeout.
- No actual pricing or billed cost verification. Prompt management code and
  local fallback tested; no remote prompt was created or edited. User may
  opt in by creating the static managed prompt in their project.
- The historical semantic benchmark was not rerun, and Docker not rebuilt.
- ZIP contains no real .env, runtime DB, virtual environment or model weights.
  Credentials are kept server-side; original .env must be restored locally.
- **Final cloud verification succeeded:** a second fresh Gemini request
  produced verified evidence using 245 tokens. The Observations API v2
  returned all five expected observations after a short indexing delay:
  nexacart-support, policy-retrieval, active-policy-conflicts,
  gemini-evidence-selection and exact-quote-verification.
  This confirms actual cloud trace ingestion and readback for that test.
  Cloud score ingestion was not independently read back; score export was
  verified locally.
