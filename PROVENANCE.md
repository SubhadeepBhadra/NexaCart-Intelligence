# Provenance and scope

This implementation was generated in December 2026 as an upgrade requested
by the user after an originality audit of the previous NexaCart demonstration.
The earlier project acknowledged inspiration from
https://github.com/SquareBracketsYT/llmops-dev-to-prod and its file tree
was previously found to have no declared license. This new directory
does not include the inherited evaluator or the upstream source files.
It implements its own retrieval, policy registry, evidence selector,
routing, rule engine, local review workflows, UI and benchmark.

Policy text and synthetic data are fictional and authored for this demo;
some example policies intentionally retain the previous demo's business
rules for continuity. The BM25, rank-fusion, embedding and cross-encoder
techniques are standard public methods, not inventions specific to this
project. Software APIs and model weights have their own licenses.

No blanket claim of originality, copyright clearance, trademark ownership
or permission to redistribute upstream material is made. The previous project
and this new implementation were AI-assisted. Do not represent the work as
solely independently authored by the user. This archive does not contain a
new blanket license asserted over upstream work. Choose publication terms
after confirming rights for any included third-party components.

A subsequent AI-assisted observability upgrade adds the optional Langfuse SDK
adapter, metadata-only tracing, prompt version selection and new tests. It
retains the rewritten RAG implementation and the original provenance caveats.

The December 18 reliability revision adds nexacart/intent.py,
nexacart/reliability.py, ID-based evidence validation, scoped follow-ups,
conservative fallback, and regression tests. The evaluation uses previously
authored cases; it is not independent validation, nor proof of originality.
