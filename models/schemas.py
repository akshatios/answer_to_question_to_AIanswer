from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class ProcessingStatus(str, Enum):
    PENDING   = "pending"
    EXTRACTING = "extracting"
    PARSING   = "parsing"
    GENERATING = "generating"
    BUILDING  = "building"
    DONE      = "done"
    FAILED    = "failed"


# ── Internal data models ──────────────────────────────────────────────────────

class AnswerItem(BaseModel):
    model_config = {"frozen": False}
    number: str = Field(..., description="Question number like 'a)', '1.', 'Q2'")
    text: str   = Field(..., description="Full extracted answer text")


class QuestionItem(BaseModel):
    number: str   = Field(..., description="Corresponding answer number")
    question: str = Field(..., description="AI-generated question")
    original_answer: str = Field(..., description="Original answer text used")


class AnswerSheetItem(BaseModel):
    number: str   = Field(..., description="Question number")
    question: str = Field(..., description="The question text")
    answer: str   = Field(..., description="AI-generated answer")


# ── Job tracking ──────────────────────────────────────────────────────────────

class JobRecord(BaseModel):
    job_id: str
    original_filename: str
    filenames: list[str] = []
    pdf_count: int = 1
    status: ProcessingStatus = ProcessingStatus.PENDING
    message: str = "Job created, waiting to start."
    total_answers: int = 0
    questions_generated: int = 0
    answers_generated: int = 0
    error: Optional[str] = None


# ── API request / response ────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    job_id: str
    message: str
    status_url: str
    pdf_count: int = 1


class JobStatusResponse(BaseModel):
    job_id: str
    status: ProcessingStatus
    message: str
    pdf_count: int = 1
    total_answers: int = 0
    questions_generated: int = 0
    answers_generated: int = 0
    download_url: Optional[str] = None
    download_answers_url: Optional[str] = None
    error: Optional[str] = None
