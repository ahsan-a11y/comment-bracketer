import io
import logging
from pathlib import Path

import pdfplumber
from pdf2image import convert_from_path
from PIL import Image

from app.config import get_settings
from app.models.schemas import PageContent
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

VISION_OCR_PROMPT = (
    "You are an OCR engine. Extract ALL text from this scanned document page exactly as written. "
    "Preserve the original structure: headings, numbered lists, bullet points, paragraph breaks, "
    "indentation, and any tables. Return ONLY the extracted text — no commentary, no formatting "
    "instructions, no markdown code fences."
)

MIN_TEXT_THRESHOLD = 50


def _image_to_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _detect_rotation(pdf_path: str, page_number: int) -> int:
    """Detect page rotation from PDF metadata."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            if page_number - 1 < len(pdf.pages):
                page = pdf.pages[page_number - 1]
                rotation = getattr(page, "rotation", 0) or 0
                if isinstance(rotation, int):
                    return rotation
    except Exception:
        pass
    return 0


async def extract_pdf(pdf_path: str, llm_client: LLMClient | None = None) -> list[PageContent]:
    """Extract text from every page — pdfplumber first, GPT-4o vision fallback for scanned pages."""
    settings = get_settings()
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    pages: list[PageContent] = []

    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_num = i + 1
            text = page.extract_text() or ""
            pages.append(
                PageContent(
                    page_number=page_num,
                    text=text.strip(),
                    extraction_method="pdfplumber",
                )
            )

    scanned_pages = [p for p in pages if len(p.text) < MIN_TEXT_THRESHOLD]

    if scanned_pages and llm_client:
        logger.info(
            f"Found {len(scanned_pages)} scanned pages in {path.name}, using vision OCR"
        )
        try:
            all_images = convert_from_path(pdf_path, dpi=settings.vision_dpi)
        except Exception as e:
            logger.error(f"pdf2image conversion failed: {e}")
            return pages

        for page in scanned_pages:
            idx = page.page_number - 1
            if idx >= len(all_images):
                continue

            img = all_images[idx]

            rotation = _detect_rotation(pdf_path, page.page_number)
            if rotation:
                logger.info(f"Page {page.page_number}: rotating {rotation}° to correct orientation")
                img = img.rotate(-rotation, expand=True)

            img_bytes = _image_to_bytes(img)
            try:
                extracted = await llm_client.complete_vision(
                    system_prompt=VISION_OCR_PROMPT,
                    images=[img_bytes],
                )
                page.text = extracted.strip()
                page.extraction_method = "gpt4o_vision"
                logger.info(
                    f"Page {page.page_number}: vision OCR extracted {len(page.text)} chars"
                )
            except Exception as e:
                logger.error(f"Vision OCR failed for page {page.page_number}: {e}")

    return pages
