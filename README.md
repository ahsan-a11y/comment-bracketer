# CEQA Comment Letter Bracketer

A tool that extracts individual comments from CEQA (California Environmental Quality Act) public comment letter PDFs and produces structured JSON output using OpenAI's GPT-4o.

---

## How to Run the Tool

### Prerequisites

- Python 3.11+
- poppler (for PDF rasterization of scanned documents)
- An OpenAI API key with access to GPT-4o

```bash
# Install poppler
# macOS
brew install poppler
# Ubuntu/Debian
sudo apt-get install poppler-utils
```

### Setup

```bash
# Create virtual environment and install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure API key
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### Option 1: CLI

```bash
# Process a single PDF
python scripts/run_single.py path/to/letter.pdf --output output/

# Process all PDFs in a directory
python scripts/run_batch.py samples/tests_letters/ --output output/tests/
```

### Option 2: REST API

```bash
# Start the server
uvicorn app.main:app --reload

# Health check
curl http://localhost:8000/api/health

# Process a single PDF
curl -X POST http://localhost:8000/api/bracket \
  -F "file=@samples/examples/DFW_comments .pdf"

# Process multiple PDFs
curl -X POST http://localhost:8000/api/bracket/batch \
  -F "files=@letter1.pdf" \
  -F "files=@letter2.pdf"
```

### Option 3: Docker

```bash
docker compose up -d
# API available at http://localhost:8080
```

### Run Tests

```bash
pytest tests/test_bracketer.py -v -s
```

---

## Approach to Extracting and Numbering Comments

### Three-Stage Pipeline

The tool processes each PDF through three stages:

**Stage 1 — PDF Text Extraction.** Uses pdfplumber to extract text from each page with page numbers preserved. For scanned pages (detected when extracted text is fewer than 50 characters), falls back to GPT-4o vision — each page is rasterized to a PNG at 200 DPI and sent to the vision API for OCR. Page rotation is detected from PDF metadata and corrected before OCR.

**Stage 2 — Metadata Detection + Comment Bracketing.** Two sequential LLM calls per commenter:
- First call extracts metadata: who wrote the letter, their agency, the SCH number, and — for multi-commenter PDFs — structured page boundaries identifying where each commenter's section starts and ends.
- Second call does the actual bracketing: given the commenter's text section and a detailed CEQA-specific system prompt, GPT-4o identifies each individual comment, extracts its full text, assigns a topic category, and notes the page number and original section label.

**Stage 3 — Deterministic Post-Processing.** Four steps run after every LLM call to ensure consistency:
1. **Preamble filtering** — Removes comments extracted from project description summaries, agency role introductions, and other non-comment sections that the LLM occasionally misidentifies.
2. **Attachment merging** — If the LLM splits a single mitigation measure document (like "Tribal Monitoring") into multiple comments, they are merged back into one based on matching section labels.
3. **Deduplication** — Removes near-duplicate comments (>85% word overlap), which can occur in multi-commenter PDFs when text sections overlap.
4. **ID assignment + topic validation** — Assigns stable IDs (e.g., `CDFW-1`, `CDFW-2`) per commenter, and validates topic categories against the standard CEQA EIR categories using fuzzy matching.

### Comment Numbering

Comments are numbered sequentially within each commenter's letter using the agency abbreviation as prefix:
- Single-commenter: `CDFW-1`, `CDFW-2`, ..., `CDFW-6`
- Multi-commenter: `OCSD-1`, `OCSD-2`, `Hardy-1`, `Hoffman-1`, `Hoffman-2`, `Hoffman-3`

The numbering resets for each commenter within a multi-commenter PDF.

### The Core Bracketing Prompt

The prompt in `app/prompts/bracketing.py` encodes CEQA domain knowledge that generic instructions would miss:
- One comment = one distinct environmental issue (not one paragraph or one numbered item)
- Issue + Recommendation about the same topic = one comment
- Regulatory/permit letters: each permit type is a separate comment
- Structural sections (Environmental Data, Filing Fees, Conclusion) are separate comments when they contain specific requests
- Project description summaries and agency role introductions are NOT comments
- Email body text is a cover letter when attachments are present — only attachments count
- Cross-references to other agencies within a permit section are part of that permit's comment
- When in doubt, split rather than combine

---

## Results

### Gold Standard Validation

Validated against `example_splits.pdf` (Dewberry Engineers' professional bracketing of 3 comment letters). Verified across **5 consecutive runs — 100% consistency rate (15/15 exact matches)**:

| Letter | Gold Standard | Our Output | Notes |
|--------|:---:|:---:|-------|
| DFW (CDFW email) | 6 | **6** | 3 labeled COMMENT sections + Environmental Data + Filing Fees + Conclusion |
| WQCB (Water Board) | 9 | **9** | Basin Plan + Antidegradation + 7 permit types |
| UAIC (Tribal) | 7 | **7** | 5 numbered TCR recommendations + Tribal Monitoring + Unanticipated Discoveries |

### Test Letters (different CEQA project, no gold standard)

| Letter | Type | Comments | Commenters | Key Challenges |
|--------|------|:---:|:---:|----------------|
| CDFW (scanned) | Scanned PDF | 7 | 1 | Full vision OCR on 4 pages, labeled COMMENT #1-#5 + structural sections |
| OCSD (multi) | Multi-commenter | 7 | 4 | 4 separate letters/emails in one PDF, automatic page boundary detection |
| OCTA (scanned+rotated) | Scanned, 270° rotated | 2 | 1 | Rotation auto-correction before OCR |
| Public Law Center (multi) | Multi-commenter, prose | 9 | 3 | Prose splitting for advocacy letter, structured comments from Pat Coleman, simple question from Oscar Uranga |

**Total: 47 comments extracted across 7 PDFs from 2 different CEQA projects.**

---

## How I Handled Edge Cases

### Nested Comments and Numbered Sections

Different letters use wildly different structures. The tool adapts to each:

- **Explicitly labeled** (CDFW "COMMENT #1", "COMMENT #2"): Primary split follows the author's labels. Each labeled section becomes one comment, including both the "Issue:" and "Recommendation:" text.
- **Sectioned by heading** (WQCB): Water board letters organize by regulatory topic — Basin Plan, Antidegradation, Construction Storm Water, Section 404, etc. Each subsection heading = one comment, because the agency needs to respond to each regulatory requirement individually.
- **Numbered recommendation lists** (UAIC 1-5): Each numbered item is a separate comment. The prompt explicitly requires extracting every item in a numbered list — early iterations would stop after items 1-2 and skip the rest.
- **Pure prose with no numbering** (Public Law Center): Split by topic shifts. A paragraph about housing affordability is separate from a paragraph about school impacts, but statistical data supporting the same argument stays with that argument.
- **Questions in emails** (Hoffman Company): Each distinct question is a separate comment that the agency must respond to.

### Missing Numbering / Multi-Topic Paragraphs

When a letter has no numbering at all (like the Public Law Center advocacy letter), the tool splits by topic. If a single paragraph mentions both housing AND environmental justice, the model is instructed to keep them together only if they're arguing the same point — otherwise split. In practice, the Public Law Center letter was split into 3 comments (opening request, housing data argument, closing ask for EIR guidance), which reflects the distinct issues the agency would need to respond to.

### Scanned/Image PDFs

Two of the test letters (CDFW and OCTA) are fully scanned — pdfplumber returns essentially no text. The tool detects this automatically (text length < 50 chars per page) and falls back to GPT-4o vision OCR. Each page is rasterized to PNG at 200 DPI via pdf2image/poppler and sent individually to the vision API.

The OCTA letter has an additional challenge: the single page is rotated 270° in the PDF metadata. The tool detects this rotation and corrects the image before sending to the vision API. Without correction, the OCR returns garbled text.

### Multi-Commenter Compilations

The OCSD and Public Law Center PDFs each contain multiple separate letters/emails compiled into a single file. Without multi-commenter detection, the tool would either attribute all comments to the first commenter or produce duplicate comments.

The solution is a two-step process:
1. The metadata extraction prompt identifies all commenters and returns structured page boundaries (e.g., "Adam Nazaroff: pages 1-3, Ginelle Hardy: page 4, Mike Johnston: page 5, Justin Esayian: pages 6-7").
2. Each commenter's section is sliced and processed independently with a separate bracketing call that instructs the LLM to only extract comments from that specific commenter.

The metadata prompt also distinguishes forwarded email chains (single commenter with routing) from true multi-commenter compilations (different organizations in one PDF).

### Email Chains with Attachments

The UAIC letter is a forwarded email chain with three attached policy documents. Early iterations of the tool extracted the email body text as separate comments ("we were not notified for consultation" and "the TCR chapter is very flawed"), producing 9 comments instead of the gold standard's 7.

The fix: the prompt treats email body text as a cover letter when attachments are present. The substantive comments come from the attachments only — 5 numbered TCR Chapter Recommendations (each as a separate comment) + Tribal Monitoring (one comment) + Unanticipated Discoveries (one comment) = 7.

### LLM Over-Splitting of Attachments

Even with clear prompt instructions, GPT-4o sometimes splits a single mitigation measure document into multiple comments based on paragraph breaks (e.g., splitting "Tribal Monitoring" into Background, Mitigation Measure, and Additional Guidelines). A deterministic post-processing step merges comments that share the same section label back into one comment. This ensures the output is consistent regardless of how the LLM internally divides the text.

---

## Where It Still Fails

1. **Text coverage is artificially low.** The coverage metric (35-72%) compares word-level overlap between extracted comments and the full letter text. Boilerplate that correctly isn't extracted as comments — letterheads, addresses, "Dear X", signature blocks, email routing — drags down the number. A smarter metric would exclude known non-comment sections.

2. **Blank scanned pages.** The last page of the OCSD PDF (page A-71) is a nearly blank scanned page that vision OCR returns ~36 characters for. There's simply no content to extract.

3. **Cost for scanned PDFs.** Each scanned page requires a separate GPT-4o vision API call. A 4-page scanned letter costs ~$0.10-0.15 vs ~$0.03 for a text-extractable letter.

4. **Untested letter formats.** The tool has been tested on 7 PDFs from 2 projects. Real-world CEQA projects include very long letters (20+ pages), form letters (hundreds of identical submissions), non-English comments, hand-annotated PDFs, and letters with embedded tables or figures. These are untested.

5. **Subjectivity at the margins.** Two experienced CEQA reviewers will bracket the same letter differently. The tool produces one reasonable interpretation, but it may not match any specific reviewer's preference for ambiguous boundaries.

---

## What Surprised Me

- **How much domain knowledge the prompt needs.** Generic "extract the comments" instructions produce poor results. The prompt needs to know that Filing Fees and Environmental Data are separate comments requiring responses, that regulatory subsections should be split individually, that email routing text should be ignored, and that project description summaries are not comments even when they contain specific details. I went through several prompt iterations before reaching this level of specificity.

- **Multi-commenter PDFs are the norm, not the exception.** Agencies routinely compile multiple letters and emails into a single PDF for their response-to-comments appendix. Two of the four test PDFs were multi-commenter compilations. Without automatic detection and boundary splitting, the tool would produce garbage for half the real-world inputs.

- **Scanned PDFs in recent (2020) submissions.** I expected government agencies to submit text-based PDFs, but two of the four test letters had zero extractable text. Vision OCR is not a nice-to-have — it's required.

- **Post-processing matters as much as prompt engineering.** The LLM produces good but inconsistent output. Deterministic post-processing steps (preamble filtering, attachment merging, deduplication) are what turned "usually right" into "always right." The 100% consistency rate across 5 runs comes from these guardrails, not from the LLM alone.

- **The gold standard itself is subjective.** The example_splits.pdf treats each of UAIC's 5 numbered TCR recommendations as separate comments. A reasonable reviewer could combine recommendations 3-5 (which are all about TCR chapter language) into one comment. The tool matches the gold standard, but the gold standard is one opinion among several valid ones.

---

## What I'd Do With More Time

1. **Chunked processing for long letters.** For letters exceeding GPT-4o's context window, send pages in overlapping chunks, then reconcile comment boundaries across chunks. The current approach sends the full letter text in one call, which works for letters up to ~15-20 pages but would fail on very long submissions.

2. **Human-in-the-loop review UI.** Build a web interface where the reviewer sees extracted comments alongside the original PDF (with highlighted regions), and can merge, split, or edit comments before finalizing. This would turn the tool from "automated output" into "accelerated workflow."

3. **Confidence calibration.** Currently confidence is self-reported by the LLM (high/medium/low). With more gold-standard data, I could calibrate these scores against actual accuracy — e.g., "high confidence" comments match the gold standard 98% of the time, "low confidence" only 70%.

4. **Structured output via function calling.** Replace `response_format=json_object` with OpenAI's structured output / function calling for stricter schema adherence. This would eliminate occasional JSON parsing edge cases.

5. **Cost optimization.** Use GPT-4o-mini for metadata extraction and OCR (where the task is simpler), reserving GPT-4o for the core bracketing prompt. This could cut costs 50-70% with minimal quality loss.

6. **Caching layer.** Cache OCR results and metadata extraction by PDF hash to avoid redundant API calls when reprocessing the same file.

7. **Batch parallelization.** Process multiple PDFs concurrently (currently sequential). For a project with 50+ comment letters, this would reduce total processing time significantly.

8. **Letter type detection and specialized prompts.** Different letter types (agency formal, advocacy prose, community email, form letter) have different optimal splitting strategies. Auto-detecting the type and switching to a specialized prompt could improve accuracy on each.

---

## How I'd Evaluate Whether This Actually Works in Practice

1. **Boundary-level precision/recall.** For each comment in the gold standard, check if the tool produced a matching comment (measured by text overlap > 70%). Measure both directions: precision (what fraction of tool-extracted comments are real) and recall (what fraction of real comments were found). Missing a comment is worse than over-splitting — a missed comment means the agency fails to respond, which is grounds for legal challenge.

2. **Comment count correlation across a large corpus.** Process 50+ letters from real Final EIRs where the response-to-comments appendix provides the "answer key." Plot tool's comment count vs. human count. A consistent off-by-1 is acceptable; off-by-5 indicates a systematic problem. The correlation coefficient should be > 0.9.

3. **Inter-rater agreement as a ceiling.** Have 2-3 experienced CEQA reviewers bracket the same 10 letters independently. Measure their agreement (Cohen's kappa). The tool doesn't need to beat human agreement — it needs to approach it. If humans agree 85% of the time, the tool hitting 80% is excellent.

4. **Agency response mapping.** For letters where the Final EIR's response-to-comments section is available, check if each tool-extracted comment maps to exactly one agency response, and vice versa. Unmapped tool comments indicate false positives; unmapped agency responses indicate missed comments.

5. **Topic classification accuracy.** Compare the tool's `topic_guess` against the EIR section where the response actually appears (e.g., "Section 3.4 Biological Resources" for a wildlife comment). This validates both the extraction and the classification.

6. **Time-to-review comparison.** Have a reviewer bracket 10 letters manually (measuring time), then use the tool's output as a starting point for the same 10 letters (measuring time to review and correct). The tool succeeds if it reduces total time by at least 50%.

---

## Project Structure

```
ceqa-bracketer/
├── app/
│   ├── main.py                  # FastAPI app with CORS and lifespan
│   ├── config.py                # Pydantic Settings, env vars
│   ├── api/routes.py            # POST /api/bracket, POST /api/bracket/batch, GET /api/health
│   ├── core/pdf_extractor.py    # PDF → text (pdfplumber + GPT-4o vision fallback)
│   ├── services/
│   │   ├── bracketer.py         # Main orchestrator: PDF → list[ExtractedComment]
│   │   ├── llm_client.py        # OpenAI API wrapper (text + vision)
│   │   └── post_processor.py    # ID assignment, topic validation, dedup, merge
│   ├── models/schemas.py        # Pydantic models
│   └── prompts/
│       ├── metadata.py          # Metadata extraction prompt
│       └── bracketing.py        # Core bracketing prompt (CEQA domain knowledge)
├── tests/test_bracketer.py      # Test suite
├── scripts/
│   ├── run_single.py            # CLI: process one PDF
│   └── run_batch.py             # CLI: process directory of PDFs
├── output/                      # JSON output
│   ├── examples/                # Validated against gold standard
│   └── tests/                   # Test letter results
├── samples/                     # Sample PDFs from CEQAnet
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## Hours Spent

~8 hours total:
- ~1h: Research — reading example_splits.pdf, studying how Dewberry bracketed the 3 comment letters, understanding CEQA response-to-comments conventions, reviewing Final EIR comment-response patterns
- ~2h: Architecture and prompt engineering — the bracketing prompt went through 6+ iterations to handle regulatory templates, email chains, attachment merging, and preamble filtering
- ~2h: Implementation — PDF extraction pipeline, multi-commenter detection with page boundaries, post-processing (merge, dedup, preamble filter, topic validation)
- ~1.5h: Testing and debugging — scanned PDF rotation, null agency fields, deduplication false positives, GPT-5 compatibility testing
- ~0.5h: Dockerization, API testing
- ~1h: Consistency validation (5-run gold standard verification, prompt tuning for 100% match rate), README documentation

---

## Questions Before Shipping

1. **What's the expected volume?** If processing hundreds of letters per project, I'd want to add job queues (Celery/Redis), progress tracking, cost monitoring, and rate limit handling. The current sequential processing would be too slow.

2. **How should ID schemes work across a full project?** The current tool uses agency abbreviations (CDFW-1, OCSD-1), but real Final EIRs use letter codes (A1-1 for the first state agency letter, B1-1 for the first local agency, etc.). Should the tool accept a commenter-to-code mapping, or auto-assign codes based on commenter type?

3. **Is there a standard output schema?** Different EIR preparation firms (Dewberry, ESA, Dudek, etc.) likely have different data import formats for their response-to-comments workflows. Knowing the target format would let me tailor the output.

4. **How much human review is expected?** If this is a "draft for human review" tool, the current approach (split aggressively, let reviewers merge) is right. If it needs to be fully automated, I'd add more conservative post-processing and higher confidence thresholds.

5. **Should the tool handle non-English comments?** Some CEQA projects in areas with large Spanish-speaking populations receive comments in Spanish. The current prompts are English-only.

6. **What about comment letters with embedded maps, figures, or tables?** Some agencies include annotated maps or data tables in their comments. The current tool extracts text only — visual content in figures would be missed even with vision OCR.

7. **Is there a preference for which comments get merged vs. split in ambiguous cases?** The gold standard shows one interpretation, but agencies may prefer a different granularity. Understanding whether the downstream workflow favors fewer broad comments or more granular ones would help tune the splitting threshold.
