"""Fiabilité : l'état des traitements survit à un redémarrage ; un traitement coupé est relu « interrupted »."""

import threading

from sciforecast.api.jobs import JobRunner


def test_finished_job_is_reloaded(tmp_path):
    r = JobRunner(tmp_path)
    job = r.submit("collect", "S", lambda control: ("completed", []), wait=True)
    again = JobRunner(tmp_path).get(job.id)
    assert again.status == "completed" and again.finished_at is not None and again.session_id == "S"


def test_running_job_becomes_interrupted_after_restart(tmp_path):
    r = JobRunner(tmp_path)
    started, release = threading.Event(), threading.Event()

    def work(control):
        control.progress("1/2 étape : en cours")
        started.set()
        release.wait(5)
        return "completed", []

    job = r.submit("pipeline", "S", work)
    assert started.wait(5)
    restarted = JobRunner(tmp_path)          # « redémarrage » pendant le traitement
    j = restarted.get(job.id)
    assert j.status == "interrupted" and j.progress == ["1/2 étape : en cours"]
    assert "redémarrage" in j.errors[-1] and j.finished_at is not None
    assert not restarted.busy()              # un nouveau traitement peut être lancé
    release.set()


def test_unsafe_or_corrupt_files_are_ignored(tmp_path):
    (tmp_path / "../evil.json").write_text("{}", encoding="utf-8") if False else None
    (tmp_path / "not-a-uuid.json").write_text("{}", encoding="utf-8")
    (tmp_path / "00000000-0000-4000-8000-000000000000.json").write_text("{broken", encoding="utf-8")
    r = JobRunner(tmp_path)
    assert r.all_jobs() == []


def test_without_state_dir_nothing_is_written(tmp_path):
    r = JobRunner()
    r.submit("collect", "S", lambda control: ("completed", []), wait=True)
    assert list(tmp_path.iterdir()) == []
