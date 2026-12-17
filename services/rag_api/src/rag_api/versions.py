"""Pipeline version strings (execution plan R4.2). Every Stage 3 card imports these."""

PARSER_NAME = "pypdf"
PARSER_POLICY_VERSION = "pdf-pypdf-v3"  # v3: table regions leave the text path, one table element per row (2026-12-17); v2: wrapped-clause rule, rule B, long-line rule
DOCX_PARSER_NAME = "python-docx"
DOCX_PARSER_POLICY_VERSION = "docx-python-docx-v1"
CHUNK_VERSION = "hier-v2+hk-regulator-v1"  # v2: a table row is a chunk of its own
WORKER_VERSION = "ingest-1"
RETRIEVER_VERSION = "fts-v1"
GATE_VERSION = "gate-v1-scope-span"  # v1: scope check and span check; v0: uncalibrated placeholder
GATE_RERANK_VERSION = "gate-v2-scope-span-rerank-min-score"  # reported when a reranker threshold is set
HYBRID_RETRIEVER_VERSION = "hybrid-rrf-v1"
