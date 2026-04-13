"""
Tests for the CEQA Comment Letter Bracketer.

These tests require:
  - OPENAI_API_KEY in .env or environment
  - Sample PDFs in samples/ directory

Run with: pytest tests/test_bracketer.py -v -s
"""
import json
import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.bracketer import bracket_letter
from app.core.pdf_extractor import extract_pdf
from app.services.llm_client import LLMClient

EXAMPLES_DIR = Path("samples/examples")
TESTS_DIR = Path("samples/tests_letters")

skip_no_key = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY") and not Path(".env").exists(),
    reason="OPENAI_API_KEY not set",
)


class TestPDFExtraction:
    """Test raw PDF text extraction (no LLM calls for text-extractable PDFs)."""

    @pytest.mark.asyncio
    async def test_dfw_text_extractable(self):
        pdf = EXAMPLES_DIR / "DFW_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        pages = await extract_pdf(str(pdf), llm_client=None)
        assert len(pages) > 0
        full_text = " ".join(p.text for p in pages)
        assert "COMMENT" in full_text.upper()
        assert all(p.extraction_method == "pdfplumber" for p in pages)

    @pytest.mark.asyncio
    async def test_wqcb_text_extractable(self):
        pdf = EXAMPLES_DIR / "WQCB_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        pages = await extract_pdf(str(pdf), llm_client=None)
        assert len(pages) > 0
        full_text = " ".join(p.text for p in pages)
        assert "water quality" in full_text.lower() or "permit" in full_text.lower()

    @pytest.mark.asyncio
    async def test_uaic_text_extractable(self):
        pdf = EXAMPLES_DIR / "UAIC_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        pages = await extract_pdf(str(pdf), llm_client=None)
        assert len(pages) > 0

    @pytest.mark.asyncio
    async def test_scanned_pdf_detected(self):
        """CDFW test letter is scanned — pdfplumber should return near-empty text."""
        pdf = TESTS_DIR / "CDFW_letter_2020-03-26.pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        pages = await extract_pdf(str(pdf), llm_client=None)
        scanned = [p for p in pages if len(p.text.strip()) < 50]
        assert len(scanned) > 0, "Expected scanned pages to have minimal text"


@skip_no_key
class TestExampleLetters:
    """
    Test bracketing against the gold standard (example_splits.pdf).
    Expected counts: DFW=6, WQCB=9, UAIC=7
    """

    @pytest.mark.asyncio
    async def test_dfw_bracketing(self):
        pdf = EXAMPLES_DIR / "DFW_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.total_comments >= 5, f"Expected >=5 comments, got {result.total_comments}"
        assert result.total_comments <= 8, f"Expected <=8 comments, got {result.total_comments}"
        assert not result.is_multi_commenter
        abbrevs = {c.comment_id.split("-")[0] for c in result.comments}
        assert len(abbrevs) == 1, "Single-commenter letter should have one abbreviation prefix"

    @pytest.mark.asyncio
    async def test_wqcb_bracketing(self):
        pdf = EXAMPLES_DIR / "WQCB_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.total_comments >= 7, f"Expected >=7 comments, got {result.total_comments}"
        assert result.total_comments <= 12, f"Expected <=12 comments, got {result.total_comments}"
        topics = {c.topic_guess for c in result.comments}
        assert "Hydrology and Water Quality" in topics or any(
            "water" in t.lower() for t in topics
        )

    @pytest.mark.asyncio
    async def test_uaic_bracketing(self):
        pdf = EXAMPLES_DIR / "UAIC_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.total_comments >= 5, f"Expected >=5 comments, got {result.total_comments}"
        assert result.total_comments <= 10, f"Expected <=10 comments, got {result.total_comments}"


@skip_no_key
class TestTestLetters:
    """Test bracketing of the test letters (different CEQA project)."""

    @pytest.mark.asyncio
    async def test_cdfw_scanned(self):
        """CDFW letter is a scanned PDF — requires vision OCR."""
        pdf = TESTS_DIR / "CDFW_letter_2020-03-26.pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.total_comments >= 5, f"Expected >=5 comments, got {result.total_comments}"
        assert any(
            "biological" in c.topic_guess.lower() or "wildlife" in c.topic_guess.lower()
            for c in result.comments
        ), "Expected at least one Biological Resources comment"

    @pytest.mark.asyncio
    async def test_ocsd_multi_commenter(self):
        """OCSD letter contains multiple separate letters/emails."""
        pdf = TESTS_DIR / "OCSD_letter_2020-04-02.pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.is_multi_commenter, "Expected multi-commenter detection"
        commenters = {c.commenter for c in result.comments}
        assert len(commenters) >= 3, f"Expected >=3 commenters, got {len(commenters)}: {commenters}"

    @pytest.mark.asyncio
    async def test_octa_scanned_rotated(self):
        """OCTA letter is a single scanned page, rotated 270°."""
        pdf = TESTS_DIR / "OCTA_letter_2020-03-27.pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.total_comments >= 1, "Expected at least 1 comment from OCTA"

    @pytest.mark.asyncio
    async def test_public_law_center_multi_commenter(self):
        """Public Law Center PDF is a multi-commenter compilation with prose + structured letters."""
        pdf = TESTS_DIR / "Public_Law_Center_letter_2020-03-27.pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        assert result.is_multi_commenter, "Expected multi-commenter detection"
        commenters = {c.commenter for c in result.comments}
        assert len(commenters) >= 2, f"Expected >=2 commenters, got {len(commenters)}"


@skip_no_key
class TestPostProcessing:
    """Test ID stability and output quality."""

    @pytest.mark.asyncio
    async def test_id_format(self):
        pdf = EXAMPLES_DIR / "DFW_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        for c in result.comments:
            assert "-" in c.comment_id, f"ID should be ABBREV-N, got: {c.comment_id}"
            parts = c.comment_id.split("-")
            assert len(parts) == 2, f"ID should have exactly one dash: {c.comment_id}"
            assert parts[1].isdigit(), f"ID suffix should be numeric: {c.comment_id}"

    @pytest.mark.asyncio
    async def test_all_fields_populated(self):
        pdf = EXAMPLES_DIR / "WQCB_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        for c in result.comments:
            assert c.text.strip(), f"Comment {c.comment_id} has empty text"
            assert c.comment_summary.strip(), f"Comment {c.comment_id} has empty summary"
            assert c.topic_guess.strip(), f"Comment {c.comment_id} has empty topic"
            assert c.page >= 1, f"Comment {c.comment_id} has invalid page"
            assert c.confidence in ("high", "medium", "low")

    @pytest.mark.asyncio
    async def test_valid_topics(self):
        from app.services.post_processor import VALID_TOPICS

        pdf = EXAMPLES_DIR / "DFW_comments .pdf"
        if not pdf.exists():
            pytest.skip("Sample PDF not found")
        result = await bracket_letter(str(pdf))
        for c in result.comments:
            assert c.topic_guess in VALID_TOPICS, (
                f"Invalid topic '{c.topic_guess}' for {c.comment_id}"
            )
