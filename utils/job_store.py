import threading
from typing import Optional

from models.schemas import JobRecord, ProcessingStatus


class JobStore:
    """Thread-safe in-memory store for pipeline job records."""

    def __init__(self):
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()

    def create(self, job_id: str, original_filename: str, filenames: list[str] = None) -> JobRecord:
        record = JobRecord(
            job_id=job_id,
            original_filename=original_filename,
            filenames=filenames or [original_filename],
            pdf_count=len(filenames) if filenames else 1,
        )
        with self._lock:
            self._jobs[job_id] = record
        return record

    def get(self, job_id: str) -> Optional[JobRecord]:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **kwargs) -> Optional[JobRecord]:
        with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                return None
            for key, value in kwargs.items():
                setattr(record, key, value)
            return record

    def delete(self, job_id: str) -> bool:
        with self._lock:
            return self._jobs.pop(job_id, None) is not None

    def all_jobs(self) -> list[JobRecord]:
        with self._lock:
            return list(self._jobs.values())


# Singleton instance used across the app
job_store = JobStore()
