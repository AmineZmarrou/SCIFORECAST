"""Exécution des traitements longs en arrière-plan, avec état et annulation (cahier des charges, API).

Un seul traitement à la fois (parallélisme borné, NF05 ; quotas gratuits). L'état est en mémoire : il est
perdu au redémarrage du serveur, mais les sessions terminées restent lisibles sur disque.
"""

import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]


class Job(BaseModel):
    id: str
    kind: str
    status: JobStatus = "queued"
    session_id: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
    errors: list[str] = Field(default_factory=list)
    progress: list[str] = Field(default_factory=list)  # étapes franchies (traitements en plusieurs étapes)
    cancel_requested: bool = False


class JobControl:
    """Passé au traitement : `control()` dit si l'annulation est demandée ; `control.progress(msg)` note une étape."""

    def __init__(self, runner: "JobRunner", job_id: str) -> None:
        self._runner, self._id = runner, job_id

    def __call__(self) -> bool:
        with self._runner._lock:
            return self._runner._jobs[self._id].cancel_requested

    def progress(self, message: str) -> None:
        with self._runner._lock:
            self._runner._jobs[self._id].progress.append(message[:300])


class JobRunner:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._busy = threading.Lock()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return j.model_copy() if j else None

    def all_jobs(self) -> list[Job]:
        with self._lock:
            return [j.model_copy() for j in self._jobs.values()]

    def busy(self) -> bool:
        return self._busy.locked()

    def cancel(self, job_id: str) -> Job | None:
        with self._lock:
            j = self._jobs.get(job_id)
            if j and j.status in ("queued", "running"):
                j.cancel_requested = True
            return j.model_copy() if j else None

    def _update(self, job_id: str, **changes) -> None:
        with self._lock:
            for k, v in changes.items():
                setattr(self._jobs[job_id], k, v)

    def submit(self, kind: str, session_id: str,
               work: Callable[[Callable[[], bool]], tuple[str, list[str]]], wait: bool = False) -> Job:
        """`work(should_stop)` renvoie (statut final, erreurs). Refuse si un traitement est déjà en cours."""
        if not self._busy.acquire(blocking=False):
            raise RuntimeError("un traitement est déjà en cours")
        job = Job(id=str(uuid.uuid4()), kind=kind, session_id=session_id, created_at=datetime.now(timezone.utc))
        with self._lock:
            self._jobs[job.id] = job

        should_stop = JobControl(self, job.id)

        def run() -> None:
            try:
                self._update(job.id, status="running")
                status, errors = work(should_stop)
                if self.get(job.id).cancel_requested:
                    status = "cancelled"
                self._update(job.id, status=status, errors=errors)
            except Exception as exc:  # erreur inattendue : le job échoue, le serveur continue
                self._update(job.id, status="failed", errors=[f"{type(exc).__name__} : {str(exc)[:300]}"])
            finally:
                self._update(job.id, finished_at=datetime.now(timezone.utc))
                self._busy.release()

        t = threading.Thread(target=run, name=f"job-{job.id[:8]}", daemon=True)
        t.start()
        if wait:
            t.join()
        return self.get(job.id)
