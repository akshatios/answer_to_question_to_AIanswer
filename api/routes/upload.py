import os
import uuid
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse

from models.schemas import UploadResponse, ProcessingStatus
from core.pipeline import run_pipeline
from utils.job_store import job_store
from utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)

ALLOWED_TYPES = {"application/pdf"}
MAX_FILE_SIZE_MB = 50


@router.post("/upload-pdf", response_model=UploadResponse)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    # Validate file type
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Only PDF allowed.",
        )

    # Read and size-check
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max is {MAX_FILE_SIZE_MB} MB.",
        )

    # Save to temp
    job_id = str(uuid.uuid4())
    temp_dir = Path("temp_files") / job_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = temp_dir / f"{job_id}.pdf"
    pdf_path.write_bytes(content)

    # Register job
    job_store.create(job_id, original_filename=file.filename)
    logger.info(f"Job {job_id} created for file: {file.filename}")

    # Run pipeline in background
    background_tasks.add_task(run_pipeline, job_id, str(pdf_path))

    return UploadResponse(
        job_id=job_id,
        message="PDF uploaded. Processing started.",
        status_url=f"/api/v1/status/{job_id}",
    )


@router.get("/download-question/{job_id}")
def download_result(job_id: str):
    output_path = Path("output_files") / "question" / f"{job_id}_questions.pdf"
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="Output file not found. Job may have expired.")

    job = job_store.get(job_id)
    filename = f"questions_{job.original_filename}" if job else f"questions_{job_id}.pdf"
    return FileResponse(path=str(output_path), media_type="application/pdf", filename=filename)
