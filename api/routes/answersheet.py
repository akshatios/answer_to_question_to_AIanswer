from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from utils.job_store import job_store

router = APIRouter()


@router.get("/download-answers/{job_id}")
def download_answer_sheet(job_id: str):
    answer_path = Path("output_files") / "answer" / f"{job_id}_answers.pdf"
    if not answer_path.exists():
        raise HTTPException(status_code=404, detail="Answer sheet not found. Job may have expired.")

    job = job_store.get(job_id)
    filename = f"answers_{job.original_filename}" if job else f"answers_{job_id}.pdf"
    return FileResponse(path=str(answer_path), media_type="application/pdf", filename=filename)
