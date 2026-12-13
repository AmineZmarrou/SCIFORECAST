"""État des traitements partagé dans PostgreSQL entre deux instances (avant la répartition de charge).

Base : SCIFORECAST_TEST_DATABASE_URL (intégration continue), sinon PostgreSQL de docker compose d'après .env.
Ignoré si aucune base n'est joignable. Chaque test a sa propre table et sa propre clé de verrou.
"""

import os
import threading
import time
import uuid

import pytest

from sciforecast.config import REPO_ROOT


def _url() -> str | None:
    if os.environ.get("SCIFORECAST_TEST_DATABASE_URL"):
        return os.environ["SCIFORECAST_TEST_DATABASE_URL"]
    env = REPO_ROOT / ".env"
    if not env.exists():
        return None
    vals = dict(l.split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    u, p = vals.get("POSTGRES_USER", "").strip(), vals.get("POSTGRES_PASSWORD", "").strip()
    db = vals.get("POSTGRES_DB", "sciforecast").strip() or "sciforecast"
    return f"postgresql+psycopg://{u}:{p}@127.0.0.1:{vals.get('POSTGRES_PORT', '5432').strip() or 5432}/{db}" if u and p else None


@pytest.fixture
def engine():
    from sqlalchemy import text

    from sciforecast.storage.db import make_engine

    url = _url()
    if not url:
        pytest.skip("aucune base PostgreSQL de test")
    eng = make_engine(url)
    try:
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("PostgreSQL injoignable")
    yield eng
    eng.dispose()


@pytest.fixture
def make(engine):
    from sqlalchemy import text

    from sciforecast.api.pg_jobs import PgJobRunner

    table, key = f"test_jobs_{uuid.uuid4().hex[:8]}", int(uuid.uuid4().int % 2_000_000_000)
    runners = []

    def factory(**kw):
        r = PgJobRunner(engine, table=table, lock_key=key, **kw)
        runners.append(r)
        return r
    yield factory
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {table}"))


def blocking_work():
    started, release = threading.Event(), threading.Event()

    def work(control):
        control.progress("1/1 étape : en cours")
        started.set()
        release.wait(10)
        return "completed", []
    return work, started, release


def test_two_instances_share_state_and_the_single_job_lock(make):
    a, b = make(), make()
    work, started, release = blocking_work()
    job = a.submit("pipeline", "S", work)
    assert started.wait(5)
    seen = b.get(job.id)                                       # l'autre instance voit le traitement
    assert seen.status == "running" and seen.progress == ["1/1 étape : en cours"]
    assert b.busy()
    with pytest.raises(RuntimeError):                          # et ne peut pas en lancer un second
        b.submit("pipeline", "S", lambda c: ("completed", []))
    release.set()
    for _ in range(100):
        if b.get(job.id).finished_at:
            break
        time.sleep(0.05)
    assert b.get(job.id).status == "completed" and not b.busy()
    assert b.submit("collect", "S", lambda c: ("completed", []), wait=True).status == "completed"


def test_cancel_received_by_the_other_instance(make):
    a, b = make(), make()
    seen_cancel = threading.Event()

    def work(control):
        for _ in range(200):
            if control():
                seen_cancel.set()
                return "completed", []
            time.sleep(0.02)
        return "completed", []
    job = a.submit("pipeline", "S", work)
    time.sleep(0.1)
    b.cancel(job.id)
    assert seen_cancel.wait(5)
    for _ in range(100):
        if a.get(job.id).finished_at:
            break
        time.sleep(0.05)
    assert a.get(job.id).status == "cancelled"


def test_job_without_heartbeat_is_interrupted(make):
    from sciforecast.api.jobs import Job

    r = make(stale_s=1)
    old = Job(id=str(uuid.uuid4()), kind="pipeline", status="running", session_id="S",
              created_at=__import__("datetime").datetime(2026, 1, 1, tzinfo=__import__("datetime").timezone.utc))
    with r.engine.begin() as c:
        c.execute(r.t.insert().values(**old.model_dump(), heartbeat_at=old.created_at))
    j = r.get(old.id)
    assert j.status == "interrupted" and "instance arrêtée" in j.errors[-1]


def test_heartbeat_keeps_a_long_job_alive(make):
    r = make(stale_s=1, heartbeat_s=0.2)
    work, started, release = blocking_work()
    job = r.submit("pipeline", "S", work)
    assert started.wait(5)
    time.sleep(1.5)                                            # plus que stale_s : le battement le garde vivant
    assert r.get(job.id).status == "running"
    release.set()
    for _ in range(100):                                       # fin du traitement avant la suppression de la table
        if r.get(job.id).finished_at and not r.busy():
            break
        time.sleep(0.05)
    assert r.get(job.id).status == "completed"


def test_file_jobs_are_imported_once(make, tmp_path):
    from sciforecast.api.jobs import JobRunner

    done = JobRunner(tmp_path).submit("collect", "S", lambda c: ("completed", []), wait=True)
    r = make(import_dir=tmp_path)
    assert r.get(done.id).status == "completed"
    make(import_dir=tmp_path)                                  # deuxième import : pas de doublon
    assert [j.id for j in r.all_jobs()] == [done.id]
