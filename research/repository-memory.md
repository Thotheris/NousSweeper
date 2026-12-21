# Repository memory for NousSweeper: `tobi/qmd` vs a Python-native index

**Question.** Can [qmd](https://github.com/tobi/qmd) (v2.9.0, 2026-11-18, MIT) index whole source repos plus every future edit/agent activity as NousSweeper's repository memory, or should NousSweeper build on SQLite FTS5 + code-aware chunking + optional vectors? Tags: **[Verified]** primary source read; **[Inference]** derived; **[Proposal]** recommendation; **[Unknown]** not found/tested. No local setup was run.

## What qmd is [Verified]

- Node ≥22/Bun TypeScript CLI+MCP+SDK: SQLite **FTS5 BM25** (`porter unicode61` over `filepath,title,body`) + **sqlite-vec** vectors + LLM query expansion/reranking via local GGUF/node-llama-cpp; RRF fusion k=60 ([README](https://github.com/tobi/qmd/blob/main/README.md), [`DOCUMENTS_FTS_DDL`](https://github.com/tobi/qmd/blob/main/src/store.ts)).
- One SQLite index (`~/.cache/qmd/index.sqlite`, or project-local `.qmd/index.sqlite`): `content(hash,doc)`, `documents(collection,path,title,hash,created_at,modified_at,active)`, FTS5, `content_vectors(hash,seq,pos,model,embed_fingerprint)`, `file_sync_state(mtime,size,hash)`.
- Default models auto-download to `~/.cache/qmd/models/`: embeddinggemma-300M ~300MB, Qwen3 reranker-0.6B ~640MB, query-expansion-1.7B ~1.1GB ([`llm.ts`](https://github.com/tobi/qmd/blob/main/src/llm.ts)). Lexical `search` needs no model; `embed`/`vsearch`/hybrid `query` do. Remote OpenAI-compatible embedding is opt-in config only.

## Ingestion and chunking [Verified]

- Collection = absolute path + glob union (`pattern`, default `**/*.md`) + YAML-only `ignore[]`. Any non-hidden UTF-8 text file is read as-is ≤10MB; empty/>10MB retired/skipped. Hidden parts excluded, symlinks not followed, escaping paths skipped, built-ins `node_modules,.git,.cache,vendor,dist,build` cannot be un-ignored. **`.gitignore` is not consulted** — restate exclusions in `ignore[]` ([`reindexCollectionIn`](https://github.com/tobi/qmd/blob/main/src/store.ts)).
- Title: first `#`/`##` (`.md`), `#+TITLE:` (`.org`), else filename stem — code gets no symbol-derived title.
- **Processors** (SDK callback or trusted argv command) turn a source into 0..1000 generated Markdown docs held **only in the index**, keyed `sourcePath/key`, with caller `qmd.metadata` frontmatter. Sanctioned non-Markdown path; processor code is trusted/unsandboxed ([PROCESSORS.md](https://github.com/tobi/qmd/blob/main/docs/PROCESSORS.md)).
- Embed chunks: ~900 tokens, 15% overlap, smart breakpoints (headings ≫ code fences > rules > paragraphs), embedded as `"title | text"`. Opt-in `--chunk-strategy auto` adds tree-sitter breakpoints (class/function/type/import) for `.ts,.tsx,.js,.jsx,.py,.go,.rs` only; missing optional grammars fall back to regex; other types always regex.
- BM25 is **whole-document**; vectors per-chunk but results document-level (`qmd://collection/path`, 6-char content-hash docid, snippet, score; exact span via `get path:from:count`). No symbol, hit line-span, commit, author, or blame — `modified_at` is file mtime, docid is a hash prefix, not provenance.

## Update vs embedding, deletes, history [Verified]

- `qmd update` rescans with mtime+size fast-path (2s racy window untrusted), else read+SHA-256; new hash repoints `documents.hash`. Embeddings keyed by **content hash + model + fingerprint**, shared across collections, so `qmd embed` embeds only new/changed hashes (`-f`/model change ⇒ full re-embed). Consistency requires **both** steps; no watcher — freshness is pull-based.
- Deletes: missing paths deactivated (`active=0`, FTS trigger removes); row/content/vectors linger until `qmd cleanup` hard-deletes inactive docs/orphans and VACUUMs. Missing collection root blocks deactivation.
- **No history:** `UNIQUE(collection,path)` + orphan cleanup on update deletes the superseded content version in the same pass; qmd cannot answer "what did this say / who changed it / what did the agent do". History must live elsewhere (git + NousSweeper append-only log: commit/tree-ish, actor, timestamp, diff/content hash).

## Privacy/security [Verified]

- Local by default, but the index stores a **full copy of every indexed text** (`content.doc`) + FTS shadows — `index.sqlite` is as sensitive as the repo; secrets in matched files are copied verbatim, no redaction. Treat the index file accordingly (never commit it).
- Checked-in `.qmd/index.yml` is trust-gated: update hooks, out-of-project paths, non-default models skipped unattended (agents/CI/MCP) until `qmd trust`. MCP-HTTP is loopback + Origin/Host checks, unauthenticated if bound off-host. Processor/update commands run with user authority — config is code.

## Costs [Verified inputs, Inference arithmetic]

- [Default models](https://github.com/tobi/qmd#gguf-models-via-node-llama-cpp) total about 2 GB if all are downloaded; lexical-only needs none. A rough sizing example for long documents: 900 tokens with 15% overlap gives about 1,307 chunks per million tokens. At a hypothetical 768 dimensions and 4 bytes per dimension that is ~4 MB of raw vectors, excluding text, FTS, metadata and short-file overhead. Refresh still scans collections; one edit can require re-embedding an entire changed document, not just the edited lines. Throughput and latency remain unmeasured.

## Comparison for standalone Python NousSweeper

| | qmd sidecar | Python-native FTS5 (+optional vectors) |
|---|---|---|
| Runtime | Node/Bun and native dependencies; CLI `--json`, MCP or TypeScript SDK | Python `sqlite3` with an [FTS5-enabled SQLite build](https://www.sqlite.org/fts5.html) |
| Retrieval | Mature BM25+vectors+expansion+rerank; `qmd bench` fixtures | Lexical strong; semantic = you add embedder + vec store |
| Code awareness | Regex/AST-opt-in chunks, doc-level BM25, filename titles | Yours: `ast` symbols, chunk-level FTS5, symbol/path/line provenance |
| Freshness/history | Pull `update`+`embed`; snapshot only, no git/activity provenance | Yours: git blob/commit, edit events, actor, diffs |
| Risk | Fast-moving upstream, ~2GB models, two-step refresh, full-text copies | More upfront code; no second runtime |

## Recommendation [Proposal]

1. **Keep the evidence independent.** Git owns committed source. A local, retention-controlled ledger owns agent actions, attempts, model and skill versions, proposals, approvals, verification results and external receipts. Search is a rebuildable view of both. A search result never grants permission or proves a test passed.
2. **Separate present and past.** Start with an approved tracked-text snapshot. For each watched ref, enumerate newly reachable commits ([Git revision traversal](https://git-scm.com/docs/git-rev-list)), including intermediate edits later reverted. Use stable IDs for indexed change records and sanitized agent events. Link them to repository, revision, path, task and supporting evidence. Keep the current view distinct from historical entries. Reconcile renames, deletions and rewritten history. Do not watch private working edits by default.
3. **Bound the trial.** Use an isolated, per-project index outside the checkout. Only ingest allowlisted, secret-screened source, documentation, change records and event summaries. Exclude environments, credentials, binaries, generated files and raw transcripts. Disable repository-supplied hooks and remote embeddings. After consent to model downloads and inference, run `update` then `embed` on a controlled snapshot; expose the last fully indexed revision. Verify purge removes derived copies.
4. **Compare like with like.** Use at least 30 known-answer questions over the same corpus with `rg`, SQLite FTS5 and QMD hybrid search. Include identifiers, renamed symbols, concepts, cross-file behavior, prior rejected fixes and agent outcomes. Record recall in the first five results, first-correct rank, incremental latency, inference cost and index size. Fail the trial if current queries silently return stale code, excluded content or a different project's private data.
5. **Decision rule:** adopt QMD only if the gain in relevant results justifies another runtime and the measured refresh cost. Otherwise retain lexical and symbol search while evaluating alternatives. Test the public read-only search interface independently of the choice of index.

## Unknowns for dogfood

Embed/rerank throughput + query latency on target hardware; default vector dimension; stale-vector behaviour between `update`/`embed`; binary files matched by a glob (read as UTF-8); docid-prefix collisions at scale; any Python binding.
