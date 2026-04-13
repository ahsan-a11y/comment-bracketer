import json
import logging
from pathlib import Path

from app.config import get_settings
from app.core.pdf_extractor import extract_pdf
from app.models.schemas import (
    BracketingResult,
    CommenterBoundary,
    CommenterMetadata,
    ExtractedComment,
    LetterMetadata,
    PageContent,
)
from app.prompts.bracketing import BRACKETING_SYSTEM_PROMPT
from app.prompts.metadata import METADATA_SYSTEM_PROMPT
from app.services.llm_client import LLMClient
from app.services.post_processor import (
    assign_stable_ids,
    deduplicate,
    filter_preamble_comments,
    merge_split_attachments,
    validate_coverage,
    validate_topics,
)

logger = logging.getLogger(__name__)


def _combine_pages(pages: list[PageContent]) -> str:
    parts = []
    for p in pages:
        if p.text.strip():
            parts.append(f"--- PAGE {p.page_number} ---\n{p.text}")
    return "\n\n".join(parts)


def _pages_for_range(
    pages: list[PageContent], start_page: int | None, end_page: int | None
) -> list[PageContent]:
    if start_page is None and end_page is None:
        return pages
    return [
        p
        for p in pages
        if (start_page is None or p.page_number >= start_page)
        and (end_page is None or p.page_number <= end_page)
    ]


def _find_boundary(
    boundaries: list[CommenterBoundary] | None, commenter_name: str
) -> tuple[int | None, int | None]:
    """Find page range for a commenter from structured boundaries."""
    if not boundaries:
        return None, None

    name_lower = commenter_name.lower()
    for b in boundaries:
        if name_lower in b.commenter_name.lower() or b.commenter_name.lower() in name_lower:
            return b.start_page, b.end_page
        name_parts = [p for p in name_lower.split() if len(p) > 3]
        if any(part in b.commenter_name.lower() for part in name_parts):
            return b.start_page, b.end_page
    return None, None


async def extract_metadata(llm: LLMClient, full_text: str) -> LetterMetadata:
    result = await llm.complete_text(
        system_prompt=METADATA_SYSTEM_PROMPT,
        user_content=f"Extract metadata from this comment letter:\n\n{full_text[:12000]}",
    )
    boundaries_raw = result.get("commenter_boundaries")
    if isinstance(boundaries_raw, str):
        result["commenter_boundaries"] = None
    elif isinstance(boundaries_raw, list):
        parsed = []
        for b in boundaries_raw:
            if isinstance(b, dict) and "start_page" in b and "end_page" in b:
                parsed.append(CommenterBoundary(**b))
        result["commenter_boundaries"] = parsed if parsed else None
    return LetterMetadata(**result)


async def bracket_section(
    llm: LLMClient,
    section_text: str,
    commenter: CommenterMetadata,
    is_multi_commenter: bool = False,
) -> list[dict]:
    scope_note = ""
    if is_multi_commenter:
        scope_note = (
            f"\nIMPORTANT: This PDF contains multiple letters/emails. "
            f"Extract ONLY the comments written by {commenter.name} "
            f"({commenter.agency}). Ignore text from other commenters.\n"
        )
    user_content = (
        f"Commenter: {commenter.name}\n"
        f"Agency: {commenter.agency} ({commenter.agency_abbreviation})\n"
        f"{scope_note}\n"
        f"Comment letter text:\n\n{section_text}"
    )

    result = await llm.complete_text(
        system_prompt=BRACKETING_SYSTEM_PROMPT,
        user_content=user_content,
    )

    comments = result.get("comments", [])
    letter_type = result.get("letter_type", "agency_formal")
    notes = result.get("notes", "")

    return comments, letter_type, notes


async def bracket_letter(pdf_path: str) -> BracketingResult:
    settings = get_settings()
    llm = LLMClient()
    filename = Path(pdf_path).name

    logger.info(f"Processing: {filename}")

    pages = await extract_pdf(pdf_path, llm_client=llm)
    if not pages:
        return BracketingResult(
            filename=filename,
            total_comments=0,
            comments=[],
            letter_type="unknown",
            processing_notes="No text could be extracted from PDF",
            is_multi_commenter=False,
        )

    full_text = _combine_pages(pages)
    logger.info(f"Extracted {len(pages)} pages, {len(full_text)} total chars")

    metadata = await extract_metadata(llm, full_text)
    logger.info(
        f"Metadata: {len(metadata.commenters)} commenter(s), "
        f"multi={metadata.is_multi_commenter}, "
        f"project={metadata.project_name}"
    )

    all_comments: list[ExtractedComment] = []
    all_notes: list[str] = []
    letter_type = "agency_formal"

    for commenter in metadata.commenters:
        if not commenter.name:
            commenter.name = commenter.agency or "Unknown"
        if not commenter.agency:
            commenter.agency = commenter.name
        if not commenter.agency_abbreviation:
            parts = (commenter.agency or commenter.name or "UNK").split()
            commenter.agency_abbreviation = parts[-1] if parts else "UNK"

        if metadata.is_multi_commenter and metadata.commenter_boundaries:
            start_page, end_page = _find_boundary(
                metadata.commenter_boundaries, commenter.name
            )
            section_pages = _pages_for_range(pages, start_page, end_page)
            logger.info(
                f"Commenter '{commenter.name}': pages {start_page}-{end_page} "
                f"({len(section_pages)} pages)"
            )
        else:
            section_pages = pages

        section_text = _combine_pages(section_pages)
        if not section_text.strip():
            logger.warning(f"Empty section for {commenter.name}, using full text")
            section_text = full_text

        raw_comments, lt, notes = await bracket_section(
            llm, section_text, commenter, metadata.is_multi_commenter
        )
        letter_type = lt
        if notes:
            all_notes.append(f"[{commenter.agency_abbreviation}] {notes}")

        for rc in raw_comments:
            ec = ExtractedComment(
                comment_id="",
                comment_number=rc.get("comment_number", 0),
                commenter=commenter.name,
                title=commenter.title,
                agency=commenter.agency,
                text=rc.get("text", ""),
                comment_summary=rc.get("comment_summary", ""),
                topic_guess=rc.get("topic_guess", "General/Administrative"),
                page=rc.get("page", 1),
                section_label=rc.get("section_label"),
                confidence=rc.get("confidence", "medium"),
                sch_number=metadata.sch_number,
            )
            all_comments.append(ec)

        all_comments_for_commenter = [
            c for c in all_comments if c.commenter == commenter.name
        ]
        assign_stable_ids(all_comments_for_commenter, commenter.agency_abbreviation)

    all_comments = filter_preamble_comments(all_comments)
    all_comments = merge_split_attachments(all_comments)
    all_comments = deduplicate(all_comments)
    all_comments = validate_topics(all_comments)

    for commenter in metadata.commenters:
        commenter_comments = [c for c in all_comments if c.commenter == commenter.name]
        abbrev = commenter.agency_abbreviation or commenter.name.split()[-1]
        assign_stable_ids(commenter_comments, abbrev)

    section_text_for_coverage = full_text
    coverage = validate_coverage(section_text_for_coverage, all_comments)
    coverage_note = f"Text coverage: {coverage:.0%}"
    all_notes.append(coverage_note)

    return BracketingResult(
        filename=filename,
        total_comments=len(all_comments),
        comments=all_comments,
        letter_type=letter_type,
        processing_notes="; ".join(all_notes) if all_notes else None,
        is_multi_commenter=metadata.is_multi_commenter,
    )
