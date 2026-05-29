from fastapi import APIRouter, HTTPException
from models.schemas import JobStatusResponse
from utils.job_store import job_store

router = APIRouter()


@router.get("/status/{job_id}", response_model=JobStatusResponse)
def get_status(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    is_done = job.status == "done"
    return JobStatusResponse(
        job_id=job_id,
        status=job.status,
        message=job.message,
        pdf_count=job.pdf_count,
        total_answers=job.total_answers,
        questions_generated=job.questions_generated,
        answers_generated=job.answers_generated,
        download_url=f"/api/v1/download-question/{job_id}" if is_done else None,
        download_answers_url=f"/api/v1/download-answers/{job_id}" if is_done else None,
        error=job.error,
    )
