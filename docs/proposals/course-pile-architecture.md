# Bookify: from one PDF to a pile of course materials (proposed architecture)

*Research date: 2026-12-20. Status: proposal, not implemented.*

## 0. What exists today and why it's not enough

- `intake/` takes **one PDF**. It uses Poppler (`pdftotext -layout`, `pdfimages`), sandboxed with bwrap, with optional Tesseract OCR. The output is `manifest.json`: one `sourceId`, per-page text, image SHA hashes and OCR records. It also writes `changes.json` with a per-page diff.
- `authoring/plan.py` builds a work list from **one** manifest. Each item is `sourceId#page`, keyed by a content hash plus the prompt and schema versions. `cache.py` is a content-addressed cache of what the agent produced. `apply.py` merges an agent draft into `book.yaml` and adds `{sourceId, page}` anchors.
- `authoring/record.py` validates `record.json`. It has **one `source`** object (`id`, `sha256`, `pages`, `intakeManifest`). It also holds `coverage[]` per page, `derivations[]` (reorder/ocr/external), `uncertainty[]` and `decisions[]`.

The building blocks are the right ones: hashes, a closed schema, agent output kept as evidence, and the verifier as the gate. The limit is that **everything assumes one PDF, read in page order, small enough to fit in context.** The proposal therefore adds a *corpus* layer underneath and a *concept/outline* layer between intake and authoring. It keeps the per-source manifest, the content-hash cache, anchors and the verifier exactly as they are. It does not replace any of them.

## 1. Design principles (opinionated)

1. **The engine measures and the agent judges.** Deterministic code handles hashing, parsing, rendering, chunking, near-duplicate detection, graph checks, topological sort, coverage accounting and building context packs. The LLM agent handles classification it is unsure of, concept naming, merging, prerequisite edges, chapter order, exam weighting and the prose. Every agent judgement is written to disk as JSON with a schema and stored under the hash of its inputs, the same pattern `plan/apply` uses today.
2. **The core install stays light.** It remains CPU-only with Poppler, Tesseract, python-pptx, a small MinHash library and Pillow. Heavy ML (layout models, formula OCR, ASR, embeddings) goes in **optional extras** and is never needed for a correct book.
3. **The agent's eyes are the default math and diagram OCR.** The agent is already a multimodal LLM, so the engine renders cropped regions and the agent transcribes them to Typst math or table YAML. Everything machine-read stays `inferred` and needs a cross-check, which matches today's OCR rules.
4. **Anchors become finer, not different.** `{sourceId, page}` becomes `{sourceId, unit, region?}`. A unit is a page, a slide, a transcript segment or a heading block. Old anchors stay valid because `page` is just a unit kind.
5. **Nothing reads the whole corpus at once.** All agent work goes through bounded packs (§5).

## 2. Stage diagram

```mermaid
flowchart TD
  A[inbox/ unsorted files<br/>pdf pptx docx md jpg/png vtt/srt mp3 html-snapshots] -->|bookify corpus scan| B[corpus/corpus.json<br/>file sha, kind, sourceId, exact-dup groups, rights class guess]
  B -->|bookify corpus ingest  per-source adapters| C[corpus/sources/&lt;id&gt;/manifest.json + units/*.json<br/>Normalized Unit IR: blocks w/ bbox, role, text, math?, figure crops]
  C -->|bookify corpus index| D[corpus/index/<br/>chunks.jsonl, minhash near-dup pairs,<br/>optional embeddings + clusters, exam signals]
  D -->|corpus pack --stage digest| E{{AGENT MAP:<br/>classify source role, unit digests,<br/>concept mentions per unit}}
  E -->|corpus apply digests| F[corpus/digests/*.json<br/>cached by unit contentSha + promptVersion]
  F -->|concepts pack| G{{AGENT REDUCE:<br/>merge concepts, prerequisite edges,<br/>exam relevance}}
  G -->|concepts apply| H[corpus/concepts.json<br/>concept graph: nodes, aliases, unit refs, edges]
  H -->|concepts check: DAG, orphans, coverage| H
  H -->|outline pack| I{{AGENT: chapter order,<br/>source-faithful vs teachable}}
  I -->|outline apply/check| J[outline.yaml<br/>chapters -> concepts -> units, dedup decisions]
  J -->|author plan --chapter| K[existing author plan/apply<br/>book.yaml + workbook.yaml]
  K --> L[authoring/record.json v2<br/>sources[], coverage per unit]
  L --> M[build -> verify 18+ checks]
  N[new files added] -.->|scan: changed sha only| B
  C -.->|changes.json per source| D
  H -.->|dirty propagation via anchors| J
```

## 3. Stages, artifacts and who owns them

| Stage / CLI | Engine (deterministic) | Agent (judgement) | Artifact |
|---|---|---|---|
| **`bookify corpus scan --inbox DIR --workspace W`** | Walks the folder and reads magic bytes, sha256 and size caps. Assigns a stable `sourceId`, using a slug plus a short hash on collision. Groups exact duplicates by sha. Applies heuristic hints: the filename tokens `exam`, `midterm`, `sol`, `hw`, `lec\d+`, `week`; the file date; the page aspect (a 16:9 PDF is likely slides). | None | `corpus/corpus.json`, with sorted keys and no timestamps (as in `manifest.py`) |
| **`corpus ingest [--changed-only]`** | Runs one adapter per format (§4) and writes the **Unit IR**. It reuses `intake/manifest.build` for PDFs and the existing sandbox and caps. It renders page and slide PNGs plus region crops for math, figures and tables. | None | `corpus/sources/<id>/{manifest.json,units/u-0001.json,crops/,changes.json}` |
| **`corpus index`** | Splits text into chunks along unit and heading boundaries. Finds near-duplicate unit pairs with MinHash LSH on 5-word shingles at Jaccard ≥ 0.8. Matches exact slides by perceptual image hash. Computes exam signals: point values (`\[\d+ marks?\]`, `(10 pts)`), question numbering, and "Solution:" blocks. With the optional extra it also embeds chunks and clusters them deterministically: agglomerative clustering with a fixed threshold and stable tie-break. | None | `corpus/index/{chunks.jsonl,neardup.json,clusters.json,exam-signals.json}` |
| **`corpus pack --stage digest --budget N`** | Emits work packets of at most N tokens (estimated as chars ÷ 4). Each packet is a set of units plus crops, ordered by source and then unit. It skips units whose digest is already cached. | None | `corpus/packs/digest-0007.json` |
| **`corpus apply --digests FILE`** | Validates the schema. Checks that every claimed `unitRef` exists and every quoted span is actually present in the unit text (`quote ⊂ text`). Caches by `contentSha|promptVersion`, reusing `authoring/cache.py`. | Source role (`lecture`, `slides`, `notes-handwritten`, `exam`, `solutions`, `problem-set`, `textbook-excerpt`, `transcript`, `web`, `admin`), a one-paragraph digest per unit, concept mentions `{label, kind: defines/uses/examines, quote}`, transcribed math and tables for crops | `corpus/digests/<sourceId>.json` |
| **`concepts pack` / `concepts apply` / `concepts check`** | Builds the reduce packets: candidate concept labels grouped by normalised string and alias, plus cluster co-membership. Packets contain labels and digests only, never raw text. `check` enforces a DAG (lists cycles), requires every concept to have at least one `defines` or `uses` unit, flags orphan units, and computes exam weight = Σ(points × mentions in exam/problem-set units). | Merge or split concepts, choose canonical names, add `prereq` edges with a one-line justification and an evidence unit, and resolve cycles | `corpus/concepts.json` |
| **`outline pack` / `outline apply` / `outline check`** | Produces a stable topological order of the concept DAG, with ties broken by first appearance in lecture order. That order is the *suggested* outline. `check` verifies that every unit is accounted for (`covered`/`merged`/`excluded`/`duplicate-of`), that every prerequisite comes before the concept that needs it (teachable mode), and that source order holds (source-faithful mode, which now means **course order**: lecture number, then date). | Final chapter titles and grouping, picking the canonical version among near-duplicate slides, scoping out admin material, and which exam items go in the workbook | `outline.yaml` |
| **`author plan --outline outline.yaml --chapter ch03`** (extends the existing command) | The work list becomes *the units mapped to one chapter*, across all sources, instead of the pages of one manifest. Keys become `sourceId#unit`. | Writes the chapter draft, as today | `authoring/plans/ch03.json`, `book.yaml` |
| **`author workbook`** (new) | Builds a list of exam, problem-set and solution unit pairs per chapter. Solutions are matched to their problems by question number and source pairing (`hw3.pdf` ↔ `hw3-sol.pdf`). | Rewrites or selects problems, chooses the `responseSpace` kind (existing schema), puts solutions in an appendix | `workbook.yaml` (same manuscript schema) |

### Unit IR (the core new data structure)

```json
{"schemaVersion":"1.0","sourceId":"lec03-trees","unit":"s12","kind":"slide",
 "order":12,"contentSha256":"…","textSha256":"…",
 "blocks":[{"id":"b1","role":"heading|para|list|math|table|figure|caption|speaker-note|question|solution",
            "text":"…","bbox":[x0,y0,x1,y1],"origin":"text-layer|ocr|asr|agent-transcribed",
            "confidence":"verified|inferred|unreadable","crop":"crops/s12-b4.png"}],
 "timestamps":null}
```

`order` and `unit` carry the anchor. `origin` determines provenance strength. `verified` is reserved for the text layer, which is today's rule. One unit IR per slide, page or segment keeps hashing, diffs and the cache at the same granularity as today's `page_content_sha256`.

### record.json v2

- `source` becomes `sources[]`, each with `{id, sha256, kind, role, units, intakeManifest, rights}`. A v1 record loads as `sources: [source]`.
- `coverage[]` is keyed by `(sourceId, unit)` and gains the status `duplicate-of: {sourceId, unit}` with the MinHash score. That is how overlapping lectures stay "accounted for" without being repeated.
- New derivation kinds: `merge-across-sources`, `concept-order`, `agent-transcription` (for math and tables read from crops, with a `crossCheck` field).
- `decisions[]` points to `outline.yaml` and `concepts.json` by sha256, so the verifier can tell whether the book was built from the current outline.

## 4. Format adapters (core vs. extras)

| Input | Core adapter (offline, CPU) | Optional extra |
|---|---|---|
| PDF (text layer) | The existing Poppler path, plus **`pdftotext -bbox-layout`** for block bboxes (no new dependency) and `pdftoppm` for crops | `bookify[layout]` uses **docling-slim**, which adds layout, reading order, table structure and `do_formula_enrichment` |
| PDF slides | Same as above. The unit kind becomes `slide` when the aspect ratio is ≥ 1.3 | The same layout extra |
| .pptx | **python-pptx** (MIT): text frames in z-order, tables, speaker notes (valuable: often the lecturer's actual explanation), embedded pictures. Slide PNGs come from `soffice --headless --convert-to pdf` if LibreOffice is installed; otherwise text only. | None |
| .docx / .md / .txt | **python-docx** (MIT) and a heading-split Markdown reader. Units are heading sections. | Docling also handles DOCX |
| Phone photos / scans | Pillow deskew/EXIF-rotate, then **Tesseract** (existing). Low OCR confidence sends the crop to the agent for transcription. | **RapidOCR** with PP-OCRv5 ONNX (Apache-2.0) for better handwriting and CJK |
| Transcripts .vtt/.srt | Built-in parser. Units are about 3-minute segments split on pauses, and anchors carry timestamps. | None |
| Audio/video | Not in core | **faster-whisper** (MIT, CTranslate2 int8 on CPU) |
| Web links | **The engine never fetches.** The agent saves an HTML/PDF snapshot into `inbox/` with its URL and retrieval date in a sidecar file. The engine parses the snapshot (stdlib `html.parser`, or trafilatura in an extra). | None |

**Math to Typst.** The agent transcribes formulas to LaTeX or Typst from the crops. If it writes LaTeX, conversion goes through **MiTeX** (Apache-2.0 Typst package; vendor it like the other Typst packages) or the agent writes Typst directly. Bookify's `equation.typst` already forbids `$`, `#` and `\`, so prefer native Typst and treat MiTeX only as a fallback.

## 5. Handling context limits (hierarchical map-reduce)

The approach follows RAPTOR-style recursive summarisation, which builds a tree of summaries from the bottom up. It also borrows GraphRAG's idea of community summaries, with the concept graph playing the role of the communities.

1. **Map (per unit).** Digest packets are built from raw units and are capped at about 40–60k tokens. Output: a 60–120-word digest, concept mentions with verbatim `quote` spans, and transcriptions. Results are cached by content hash, so a second run costs nothing. The engine *verifies the quotes are substrings*. That check is a cheap, deterministic guard against hallucination; RAPTOR reports about 4% of summaries containing minor hallucinations.
2. **Reduce (per cluster or source).** Concept packets hold only labels, aliases and digests, which is roughly 50× smaller than the raw text. A 600-page corpus comes to about 1,500 units. At about 100 tokens per digest that is ≈150k tokens, split over 3–5 reduce packets grouped by cluster. A final pass over the merged concept list (a few thousand tokens) sets prerequisites.
3. **Write (per chapter).** `author plan --chapter` hands over only that chapter's units in raw form, plus the digests of prerequisite chapters for continuity. Chapters are independent work items, so a host that supports subagents can run them in parallel. A single agent can run them one after another with the context cleared between chapters.
4. **The engine holds the state.** The agent never has to remember coverage. `outline check` and `corpus status --json` report what is left, so a session can resume anywhere.

## 6. Incremental re-runs

- `corpus scan` diffs file SHA hashes. A new or changed file gets ingested, and the per-source `changes.json` (existing `changes.diff`) lists the changed units.
- Digests are keyed by content, so only new units go through the map step.
- **Concept attach, not rebuild.** For new mentions, `concepts pack --delta` shows the existing concept list and asks the agent to attach each mention to a concept or propose a new one. The graph is only re-reduced when more than about 20% of the concepts change.
- **Dirty propagation.** A chapter is dirty if any of its units changed, a concept it covers gained units or edges, or an exam-weight bucket changed. `author plan` only re-plans dirty chapters, which extends today's `_is_current` logic. Exam files added late mostly change the workbook and the emphasis markers, not the book chapters.

## 7. Exam relevance

The engine counts and the agent weighs. Signals: (a) concept mentions in `exam`, `problem-set` and `solutions` units, weighted by parsed points; (b) recency (the latest exam weighs most); (c) "this will be on the exam" phrases found by regex in transcripts and speaker notes; (d) time spent, measured as the number of slides per concept. `concepts.json` stores `examWeight` with the evidence unit refs. The agent uses it to choose what gets worked examples, what goes on the cheatsheet and what the workbook covers. In source-faithful mode the weight only affects emphasis, such as a margin marker, never coverage.

## 8. Copyright and rights

- `corpus.json` assigns each source a **rights class**: `own` (student notes), `course` (instructor materials, licensed for personal study), `third-party` (textbook excerpts, web), or `unknown`. The scan guesses from metadata and filenames, and the agent confirms with the user once per batch.
- The existing `publish/rights.py` and the `--draft` gate are extended with a verify check, `rights-quote-budget`. It counts verbatim characters quoted from each `third-party` source, finds near-verbatim reuse with the same MinHash code, and counts reproduced figures. It warns above a threshold, and figures from `third-party` sources need an explicit rights record.
- Default policy: books built from mixed piles are **for personal study**. The cover or colophon records that, and the source index lists every source. Third-party text is paraphrased with anchors, never pasted in. This is engineering hygiene, not legal advice. Make it visible in SKILL.md.

## 9. Phased roadmap

**Phase 0, MVP (about 3–4 weeks): "a pile of PDFs, PPTX and notes becomes one course book"**
- `corpus scan/ingest/status`, Unit IR, and adapters for PDF (bbox-layout), PPTX (python-pptx with notes), MD/TXT, images (Tesseract), VTT/SRT
- MinHash near-duplicate detection (datasketch, MIT, pure numpy/scipy); exact-slide pHash using Pillow
- Digest packs and apply with quote-substring validation; record.json v2 with multi-source support and backward compatibility
- `outline.yaml` with `outline check` (coverage across sources, `duplicate-of`). At this stage the concept list lives inside the outline; there is no separate graph yet.
- `author plan --chapter`

**Phase 1: concept graph and workbook**
- `concepts.json`, DAG checks, stable topological order, exam signals and weights
- `author workbook` with problem/solution pairing; incremental attach and dirty-chapter propagation
- New verify checks: `coverage-multisource`, `prereq-order` (teachable), `rights-quote-budget`

**Phase 2: optional extras** (`pip install bookify-typst[layout,embed,asr,ocr-plus]`)
- `embed`: **model2vec** static embeddings (MIT, about 30 MB English or 64M-parameter multilingual, no torch), used for clustering and for suggesting concept attachments. Lookup-and-sum is deterministic.
- `layout`: docling-slim with Granite-Docling-258M (Apache-2.0), CPU-capable but slow. Enable it per source only when the bbox heuristics fail, for example on dense tables.
- `asr`: faster-whisper with int8 on CPU. `ocr-plus`: RapidOCR with PP-OCRv5.

**Phase 3: evaluation**
- A fixture "messy course" of public-domain or CC-BY materials: overlapping lecture versions, a scanned exam and a .pptx with notes. Golden coverage and outline checks go in CI, along with a benchmark prompt (extending `docs/benchmark-prompt.md`).

## 10. Library recommendations

| Library | Use | Licence | Size / CPU | Verdict |
|---|---|---|---|---|
| Poppler (existing) | PDF text, bboxes, images, rasterising | GPL (system binary, run as a separate process) | System package | **Keep** |
| Tesseract (existing) | OCR | Apache-2.0 | System package | **Keep** |
| python-pptx / python-docx | PPTX/DOCX | MIT | Under 1 MB, pure Python (plus lxml) | **Core** |
| datasketch | MinHash LSH | MIT | Small; numpy + scipy | **Core** (or about 80 lines of numpy) |
| model2vec | Embeddings | MIT | 30 MB, no torch, very fast on CPU | **Extra** |
| docling-slim + Granite-Docling-258M | Layout, tables, formulas, DOCX/PPTX | MIT code; Apache-2.0 model | About 50 MB base; models and torch are opt-in extras | **Extra**, best permissive option |
| RapidOCR + PP-OCRv5 ONNX | Stronger OCR | Apache-2.0 | ONNX Runtime, CPU | **Extra** |
| faster-whisper | ASR | MIT | int8 on CPU, about 1 GB RAM | **Extra** |
| MiTeX | LaTeX→Typst inside Typst | Apache-2.0 | Typst package | **Vendor** |
| pdfplumber | Character-level tables | MIT | Pure Python | Optional; bbox-layout covers most needs |
| **PyMuPDF** | — | **AGPL**/commercial | — | **Avoid** (conflicts with MIT distribution) |
| **Marker** | — | Code GPL→Apache (v2); weights modified OpenRAIL-M with revenue caps | GPU-oriented | **Avoid** in core |
| **MinerU** | — | Custom Apache-based licence with extra conditions | Heavy | **Avoid** |
| **Nougat** | — | Weights CC-BY-NC | GPU | **Avoid** |
| **olmOCR** | — | Apache-2.0 | Needs a 12–15 GB GPU | **Avoid** for local CPU use; mention only as an option for users with their own server |

Note that licences for Marker and MinerU changed during 2025–26. Check the LICENSE files again before any decision. I did not confirm the trafilatura and pix2tex licences; they are not used above except as an optional HTML parser.

## 11. Risks

1. **Concept-graph quality.** Research reports that LLM concept and prerequisite extraction "still requires expert revision" and is prompt-sensitive, and that extraction without grounding falls short. Mitigation: ground every edge in teaching order plus an evidence unit; make lecture order the tie-break; in source-faithful mode, use the graph only for checks, never for reordering.
2. **Errors in agent-transcribed math.** Mitigation: always `inferred`; render the transcription next to the crop on a contact sheet for side-by-side review (the existing contact-sheet tool); cross-check numbers.
3. **Pack-size estimation drift** across agent hosts with different context windows. Mitigation: make `--budget` explicit and have the skill pass the host's limit.
4. **Schema sprawl.** Four new artifacts. Mitigation: closed JSON schemas in `schemas/`, the same `_closed` validator style, and one `corpus status` summary.
5. **The rights class gets guessed wrong.** Mitigation: the agent confirms with the user once; the default is the strictest class, `unknown`.
6. **LibreOffice dependency for slide images.** It stays optional; without it, PPTX falls back to text and pictures only, and the gap is reported in `toolchain doctor`.
7. **Prompt injection from a pile of untrusted files.** Same rule as today: the engine never executes, the agent treats extracted text as data, and digests store quotes but never instructions.

## Sources

- Docling README / PyPI (MIT, formats, formula enrichment): https://raw.githubusercontent.com/docling-project/docling/main/README.md, https://pypi.org/pypi/docling
- DoclingDocument concept: https://docling-project.github.io/docling/concepts/docling_document/
- docling-slim (~50 MB base, extras): https://pypi.org/project/docling-slim/2.114.0/
- Granite-Docling-258M (Apache-2.0, CPU): https://ibm.com/new/announcements/granite-docling-end-to-end-document-conversion
- Docling throughput slides (2026): https://opensource.siemens.com/events/2026/slides/Panos_Vagenas__Docling_The_Open-Source_Document_AI_Engine.pdf
- Marker licence: https://github.com/datalab-to/marker/releases, https://pypi.org/project/marker-pdf/
- Marker v2 vs MinerU/Docling benchmark: https://www.marktechpost.com/2026/07/24/datalab-marker-v2-vs-mineru-docling-and-liteparse-benchmark-breakdown/
- Structured PDF extraction overview 2026: https://www.marktechpost.com/2026/07/04/structured-pdf-to-json-a-guide-to-open-source-extraction-models-in-2026/
- MinerU vs Marker licensing: https://www.file2markdown.ai/blog/marker-vs-mineru
- olmOCR (GPU requirement): https://github.com/allenai/olmocr, https://arxiv.org/abs/2502.18443
- Nougat (CC-BY-NC weights): https://github.com/facebookresearch/nougat
- UniMERNet (Apache-2.0): https://github.com/opendatalab/unimernet ; PP-FormulaNet: https://arxiv.org/abs/2503.18382
- RapidOCR (Apache-2.0): https://github.com/RapidAI/RapidOCR ; PP-OCRv5 ONNX: https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx
- faster-whisper (MIT, int8 CPU): https://github.com/SYSTRAN/faster-whisper
- PyMuPDF AGPL: https://pymupdf.readthedocs.io/en/latest/about.html ; pdfplumber vs PyMuPDF: https://pdf.oxide.fyi/docs/comparison/pdfplumber-vs-pymupdf
- model2vec (MIT, no torch): https://github.com/MinishLab/model2vec
- datasketch (MIT): https://pypi.org/project/datasketch/
- MiTeX (Apache-2.0): https://typst.app/universe/package/mitex, https://github.com/mitex-rs/mitex ; tex2typst: https://github.com/qwinsi/tex2typst
- RAPTOR: https://arxiv.org/abs/2401.18059 ; RAG vs GraphRAG evaluation: https://arxiv.org/pdf/2502.11371
- LLM course concept maps (2025): https://mdpi.com/2504-4990/7/3/103, https://arxiv.org/html/2504.08856v1
- Grounded prerequisite extraction from lecture material (2026): https://www.arxiv.org/pdf/2602.17111
