"""État des traitements dans PostgreSQL, partagé par plusieurs instances de l'API (répartition de charge).

Même interface que `JobRunner` (jobs.py), avec trois garanties entre instances :
- un seul traitement à la fois au total : verrou consultatif PostgreSQL (`pg_try_advisory_lock`) pris par
  l'instance qui exécute, sur une connexion dédiée gardée ouverte ; si l'instance meurt, la connexion se ferme
  et PostgreSQL libère le verrou ;
- annulation : écrite en base, donc visible par l'instance qui exécute, quelle que soit celle qui l'a reçue ;
- traitement coupé : l'instance qui exécute met à jour `heartbeat_at` toutes les HEARTBEAT_S secondes ; un
  traitement « running » sans battement depuis STALE_S secondes est relu comme « interrupted ».
"""

import json
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import JSON, Boolean, Column, DateTime, MetaData, String, Table, select, text
from sqlalchemy.engine import Engine

from .jobs import JOB_ID_RE, Job

HEARTBEAT_S = 10
STALE_S = 60
LOCK_KEY = 0x5C1F0FEC  # clé du verrou consultatif « un traitement à la fois »
INTERRUPTED_MSG = "traitement interrompu (instance arrêtée) ; relancez-le : le travail déjà fait est conservé"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def jobs_table(name: str = "api_jobs", metadata: MetaData | None = None) -> Table:
    return Table(
        name, metadata or MetaData(),
        Column("id", String(36), primary_key=True),
        Column("kind", String(32), nullable=False),
        Column("status", String(16), nullable=False),
        Column("session_id", String(32), index=True),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("finished_at", DateTime(timezone=True)),
        Column("heartbeat_at", DateTime(timezone=True)),
        Column("errors", JSON, nullable=False, default=list),
        Column("progress", JSON, nullable=False, default=list),
        Column("cancel_requested", Boolean, nullable=False, default=False),
    )


class PgJobControl:
    def __init__(self, runner: "PgJobRunner", job_id: str) -> None:
        self._runner, self._id = runner, job_id

    @property
    def job_id(self) -> str:
        return self._id

    def __call__(self) -> bool:
        job = self._runner._fetch(self._id)
        return bool(job and job.cancel_requested)

    def progress(self, message: str) -> None:
        job = self._runner._fetch(self._id)
        self._runner._update(self._id, progress=[*job.progress, message[:300]])


class PgJobRunner:
    def __init__(self, engine: Engine, table: str = "api_jobs", lock_key: int = LOCK_KEY,
                 import_dir: Path | None = None, stale_s: float = STALE_S, heartbeat_s: float = HEARTBEAT_S) -> None:
        self.engine, self.lock_key = engine, lock_key
        self.stale_s, self.heartbeat_s = stale_s, heartbeat_s
        self.metadata = MetaData()
        self.t = jobs_table(table, self.metadata)
        self.metadata.create_all(engine)
        if import_dir is not None:
            self._import(import_dir)

    # --- lecture / écriture ----------------------------------------------------

    def _row_to_job(self, r) -> Job:
        return Job(id=r.id, kind=r.kind, status=r.status, session_id=r.session_id, created_at=r.created_at,
                   finished_at=r.finished_at, errors=list(r.errors or []), progress=list(r.progress or []),
                   cancel_requested=bool(r.cancel_requested))

    def _stale(self, r) -> bool:
        if r.status not in ("queued", "running"):
            return False
        beat = r.heartbeat_at or r.created_at
        return beat < _now() - timedelta(seconds=self.stale_s)

    def _mark_interrupted(self, r) -> None:
        with self.engine.begin() as c:
            c.execute(self.t.update().where(self.t.c.id == r.id, self.t.c.status.in_(("queued", "running")))
                      .values(status="interrupted", finished_at=_now(),
                              errors=[*(r.errors or []), INTERRUPTED_MSG]))

    def _fetch(self, job_id: str) -> Job | None:
        with self.engine.connect() as c:
            r = c.execute(select(self.t).where(self.t.c.id == job_id)).first()
        if r is None:
            return None
        if self._stale(r):
            self._mark_interrupted(r)
            return self._fetch(job_id)
        return self._row_to_job(r)

    def _update(self, job_id: str, **values) -> None:
        with self.engine.begin() as c:
            c.execute(self.t.update().where(self.t.c.id == job_id).values(**values))

    def _import(self, directory: Path) -> None:
        """Reprend une fois les traitements enregistrés en fichiers (mode une instance) s'ils manquent en base."""
        if not directory.is_dir():
            return
        with self.engine.begin() as c:
            known = set(c.execute(select(self.t.c.id)).scalars())
            for f in sorted(directory.glob("*.json")):
                if not JOB_ID_RE.match(f.stem) or f.stem in known:
                    continue
                try:
                    j = Job.model_validate_json(f.read_text(encoding="utf-8"))
                except ValueError:
                    continue
                if j.status in ("queued", "running"):
                    j.status, j.finished_at = "interrupted", j.finished_at or _now()
                c.execute(self.t.insert().values(**j.model_dump(), heartbeat_at=j.finished_at))

    # --- interface de JobRunner ----------------------------------------------------

    def get(self, job_id: str) -> Job | None:
        return self._fetch(job_id)

    def all_jobs(self) -> list[Job]:
        with self.engine.connect() as c:
            rows = c.execute(select(self.t).order_by(self.t.c.created_at)).all()
        for r in rows:
            if self._stale(r):
                self._mark_interrupted(r)
        with self.engine.connect() as c:
            return [self._row_to_job(r) for r in c.execute(select(self.t).order_by(self.t.c.created_at)).all()]

    def busy(self) -> bool:
        with self.engine.connect() as c:
            got = c.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": self.lock_key}).scalar()
            if got:
                c.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": self.lock_key})
            return not got

    def cancel(self, job_id: str) -> Job | None:
        with self.engine.begin() as c:
            c.execute(self.t.update().where(self.t.c.id == job_id, self.t.c.status.in_(("queued", "running")))
                      .values(cancel_requested=True))
        return self._fetch(job_id)

    def submit(self, kind: str, session_id: str, work: Callable, wait: bool = False) -> Job:
        lock_conn = self.engine.connect()
        try:
            got = lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": self.lock_key}).scalar()
            lock_conn.commit()
        except Exception:
            lock_conn.invalidate()
            lock_conn.close()
            raise
        if not got:
            lock_conn.close()
            raise RuntimeError("un traitement est déjà en cours")
        def release() -> None:
            try:
                lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": self.lock_key})
                lock_conn.commit()
            except Exception:
                lock_conn.invalidate()
                raise
            finally:
                lock_conn.close()

        try:
            job = Job(id=str(uuid.uuid4()), kind=kind, session_id=session_id, created_at=_now())
            with self.engine.begin() as c:
                c.execute(self.t.insert().values(**job.model_dump(), heartbeat_at=job.created_at))
            control = PgJobControl(self, job.id)
            stop_beat = threading.Event()
        except Exception:
            release()
            raise

        def beat() -> None:
            while not stop_beat.wait(self.heartbeat_s):
                try:
                    self._update(job.id, heartbeat_at=_now())
                except Exception:  # noqa: BLE001 - base momentanément injoignable : battement suivant
                    pass

        def run() -> None:
            try:
                beater = threading.Thread(target=beat, daemon=True, name=f"beat-{job.id[:8]}")
                beater.start()
                self._update(job.id, status="running", heartbeat_at=_now())
                status, errors = work(control)
                if control():
                    status = "cancelled"
                self._update(job.id, status=status, errors=list(errors))
            except Exception as exc:  # noqa: BLE001 - le job échoue, le serveur continue
                self._update(job.id, status="failed", errors=[f"{type(exc).__name__} : {str(exc)[:300]}"])
            finally:
                stop_beat.set()
                try:
                    self._update(job.id, finished_at=_now(), heartbeat_at=_now())
                finally:
                    release()

        try:
            t = threading.Thread(target=run, name=f"job-{job.id[:8]}", daemon=True)
            t.start()
        except Exception:
            release()
            raise
        if wait:
            t.join()
        return self.get(job.id)


def dumps(job: Job) -> str:  # utilitaire de débogage
    return json.dumps(job.model_dump(mode="json"), ensure_ascii=False)
