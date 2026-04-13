import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, UploadFile, HTTPException

from app.config import get_settings
from app.models.schemas import BracketingResult, HealthResponse
from app.services.bracketer import bracket_letter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
async def health():
    settings = get_settings()
    return HealthResponse(status="ok", model=settings.openai_model)


@router.post("/bracket", response_model=BracketingResult)
async def bracket_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="File must be a PDF")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        result = await bracket_letter(tmp_path)
        result.filename = file.filename
        return result
    except Exception as e:
        logger.exception(f"Error processing {file.filename}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@router.post("/bracket/batch", response_model=list[BracketingResult])
async def bracket_batch(files: list[UploadFile] = File(...)):
    results = []
    for file in files:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            continue
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        try:
            result = await bracket_letter(tmp_path)
            result.filename = file.filename
            results.append(result)
        except Exception as e:
            logger.exception(f"Error processing {file.filename}")
            results.append(
                BracketingResult(
                    filename=file.filename,
                    total_comments=0,
                    comments=[],
                    letter_type="error",
                    processing_notes=f"Error: {str(e)}",
                    is_multi_commenter=False,
                )
            )
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    return results
