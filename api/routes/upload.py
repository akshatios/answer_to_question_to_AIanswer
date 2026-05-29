import os
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse

from models.schemas import UploadResponse, ProcessingStatus
from core.pipeline import run_pipeline, run_multi_pipeline
from utils.job_store import job_store
from utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)

ALLOWED_TYPES = {"application/pdf"}
MAX_FILE_SIZE_MB = 50
MAX_FILES = 10


@router.post("/upload-pdf", response_model=UploadResponse)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Only PDF allowed.")

    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max is {MAX_FILE_SIZE_MB} MB.")

    job_id = str(uuid.uuid4())
    temp_dir = Path("temp_files") / job_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = temp_dir / f"{job_id}.pdf"
    pdf_path.write_bytes(content)

    job_store.create(job_id, original_filename=file.filename)
    logger.info(f"Job {job_id} created for file: {file.filename}")

    background_tasks.add_task(run_pipeline, job_id, str(pdf_path))

    return UploadResponse(
        job_id=job_id,
        message="PDF uploaded. Processing started.",
        status_url=f"/api/v1/status/{job_id}",
        pdf_count=1,
    )


@router.post("/upload-multi-pdf", response_model=UploadResponse)
async def upload_multi_pdf(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
):
    if len(files) < 1:
        raise HTTPException(status_code=400, detail="At least 1 PDF required.")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=400,
            detail=f"Max {MAX_FILES} PDFs allowed at once.")

    job_id = str(uuid.uuid4())
    temp_dir = Path("temp_files") / job_id
    temp_dir.mkdir(parents=True, exist_ok=True)

    pdf_paths = []
    filenames = []
    for i, file in enumerate(files):
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(status_code=400,
                detail=f"File '{file.filename}' is not a PDF.")
        content = await file.read()
        size_mb = len(content) / (1024 * 1024)
        if size_mb > MAX_FILE_SIZE_MB:
            raise HTTPException(status_code=413,
                detail=f"File '{file.filename}' too large ({size_mb:.1f} MB).")
        pdf_path = temp_dir / f"{job_id}_{i}.pdf"
        pdf_path.write_bytes(content)
        pdf_paths.append(str(pdf_path))
        filenames.append(file.filename)

    job_store.create(job_id,
        original_filename=filenames[0],
        filenames=filenames,
    )
    logger.info(f"Multi-PDF job {job_id} created for {len(files)} files: {filenames}")

    background_tasks.add_task(run_multi_pipeline, job_id, pdf_paths)

    return UploadResponse(
        job_id=job_id,
        message=f"{len(files)} PDFs uploaded. Processing started.",
        status_url=f"/api/v1/status/{job_id}",
        pdf_count=len(files),
    )


@router.get("/download-question/{job_id}")
def download_result(job_id: str):
    output_path = Path("output_files") / "question" / f"{job_id}_questions.pdf"
    if not output_path.exists():
        raise HTTPException(status_code=404,
            detail="Output file not found. Job may have expired.")
    job = job_store.get(job_id)
    filename = f"questions_{job.original_filename}" if job else f"questions_{job_id}.pdf"
    return FileResponse(path=str(output_path), media_type="application/pdf", filename=filename)
