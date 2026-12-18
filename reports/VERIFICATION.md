# Observed verification (18 Dec 2026)

- Runtime dependencies installed successfully with CPU PyTorch.
- MiniLM and MS MARCO cross-encoder models downloaded and loaded successfully.
- 22 automated tests passed, including real Streamlit AppTest offline chat,
  missing credential field, automated local review ticket and pilot conflict.
- Comparative retrieval benchmark ran with the real FAISS index, MiniLM
  embeddings and cross-encoder, over 116 authored synthetic queries:
  104 answerable and 12 deliberately unanswerable. See benchmark.json.
- Real Streamlit AppTest with supplied Gemini credentials and hybrid +
  cross-encoder retrieval returned exact validated evidence for the refund
  initiation and bank-posting policies (322 tokens, 7.775 seconds).
- The initial live test attempted to set an incorrect scope control and
  did not test the conflict path. The corrected UI test uses the sidebar
  scope explicitly and passed the conflict path.
- No external order/refund actions ran. Neither external Langfuse nor Docker
  deployment was tested. API key is not included in the ZIP.
- Actual headless Chromium Streamlit run succeeded with Gemini, MiniLM/FAISS
  and cross-encoder switched on: two verified refund passages, 287 tokens,
  4.16 seconds. No password/API key input was present. Screenshot captured
  from the browser, not recreated.
- Real MiniLM + cross-encoder test in pilot scope returned two contradictory
  delivery revisions (3–5 and 8–10 days), route=escalate, reason=conflict;
  the provider was not called.
- 22 automated tests re-run after final UI adjustments: all passed.
- Benchmark reranker median warm retrieval time 70.14 ms vs 12.53 ms for
  prior vector-only. Two unknown false positives: gift cards and same-day
  delivery guarantee. This explicitly remains a relevance limitation.
