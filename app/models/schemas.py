from pydantic import BaseModel
from typing import Optional


class CommenterMetadata(BaseModel):
    name: Optional[str] = None
    title: Optional[str] = None
    agency: Optional[str] = None
    agency_abbreviation: Optional[str] = None
    date: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class CommenterBoundary(BaseModel):
    commenter_name: str
    start_page: int
    end_page: int


class LetterMetadata(BaseModel):
    commenters: list[CommenterMetadata]
    sch_number: Optional[str] = None
    project_name: Optional[str] = None
    is_multi_commenter: bool = False
    commenter_boundaries: Optional[list[CommenterBoundary]] = None


class ExtractedComment(BaseModel):
    comment_id: str
    comment_number: int
    commenter: str
    title: Optional[str] = None
    agency: str
    text: str
    comment_summary: str
    topic_guess: str
    page: int
    section_label: Optional[str] = None
    confidence: str = "medium"
    sch_number: Optional[str] = None


class BracketingResult(BaseModel):
    filename: str
    total_comments: int
    comments: list[ExtractedComment]
    letter_type: str
    processing_notes: Optional[str] = None
    is_multi_commenter: bool = False


class PageContent(BaseModel):
    page_number: int
    text: str
    extraction_method: str = "pdfplumber"


class HealthResponse(BaseModel):
    status: str
    model: str
