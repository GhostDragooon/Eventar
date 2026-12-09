# RAG state of the art, as of 2026-11-16 (research hand-back, condensed)

Tags: [V] = source page read. [S] = search snippet only. [M] = from memory, unchecked. Re-verify before citing in a decision.

- Contextual retrieval (Anthropic, 2024-09-19) [V]: retrieval failure (1 - recall@20) 5.7% baseline; contextual embeddings 3.7%; plus contextual BM25 2.9%; plus reranking (150 to 20) 1.9%. Source: https://www.anthropic.com/news/contextual-retrieval
- Late chunking (Jina) [S]: +2.7% to +3.6% relative nDCG@10 over naive chunking on BeIR (arXiv 2409.04701). A head-to-head (arXiv 2504.19754) is confounded by a reranker.
- Parent/child: no measured recall gain found [M]. It is a context-assembly tactic.
- Parsing: OmniDocBench v1.6 overall scores are mostly self-reported. Docling and Unstructured have no entries [V]. ParseBench (LlamaIndex, Apr 2026) is vendor-authored [V]. Skip ColPali-style visual retrieval; passage citation needs text.
- ViDoRe V3 (Jan 2026) nDCG@10 [V]: best text pipeline Jina-v4 plus zerank-2 reranker 63.6; best visual retriever 59.8; a visual reranker added +0.2.
- Embeddings [V]: Qwen3-Embedding (Apache-2.0, self-hostable): 0.6B 64.33, 4B 69.45, 8B 70.58 MTEB multilingual. gemini-embedding-001 68.32 [S]. BGE-M3 1024-dim, MIT [M]. No Traditional Chinese evidence found.
- pgvector 0.8.7 [V]: HNSW and IVFFlat index limit 2,000 dims for `vector`, 4,000 for `halfvec`. Without an index, search is exact.
- e-means: ships in faiss-cpu 1.16.0 [S]. No independent replication found as of 2026-11-16.
- RAPTOR, GraphRAG, LightRAG: below plain dense retrieval on QA benchmarks in the HippoRAG 2 paper, Table 2 [S].

## Checked 2026-11-29 (research hand-back, nothing executed)

- RAGFlow 1.0.0 (2026-11-06) [V]: Go services plus C/C++ libraries. Default stack Elasticsearch and MySQL (both swappable), object store, NATS, Kvrocks. 4 CPU / 16 GB / 50 GB is the recommended start, not a stated minimum. macOS not supported. No quality-metric evaluation tool found (search not exhaustive). This corrects the "monolith ... 16 GB RAM" wording in the skill body. https://github.com/infiniflow/ragflow/blob/v1.0.0/README.md
- Auto-merging retrieval [V]: LlamaIndex's example reports roughly equal results; HiChunk (arXiv 2509.11552) reports about +2.5 to +3.4 evidence-recall points on one task. Do not promise a gain.
- RAGAS [V]: standard faithfulness, context precision and recall call an LLM; ID-based and non-LLM precision and recall variants exist.
- ColBERT on pgvector [V + own arithmetic]: no MaxSim support; 500 tokens x 128 dims in halfvec is about 132 KB per chunk against 6,152 bytes for one vector(1536).
- e-means [V]: arXiv 2611.09501; faiss 1.16.0 ships contrib/e_means.
- pypdf 7.2.0 [V]: get_fields() gives name, type, value; the box needs the page widget annotations.
- pdf-lib [V]: upstream 1.17.1 (2021-11-06), effectively unmaintained. Fork @cantoo/pdf-lib 2.11.1 (2026-09-15, MIT). Standard fonts are WinAnsi only. Chinese needs fontkit plus an embedded font; verify by rendering, since text extraction can pass while glyphs are blank.
