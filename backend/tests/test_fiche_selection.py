"""Choix des articles pour les fiches : --limit compte les nouvelles fiches ; session auditée figée."""

import json

from sciforecast.cli import select_fiches

C = ["W1", "W2", "W3", "W4", "W5"]


def put(out, pid, critic="done"):
    (out / f"{pid}.json").write_text(json.dumps({"critic_status": critic}), encoding="utf-8")


def test_first_run_takes_the_first_candidates(tmp_path):
    assert select_fiches(C, tmp_path, 2) == ["W1", "W2"]


def test_second_run_moves_to_next_articles(tmp_path, monkeypatch):
    import sciforecast.analysis.fiche as fiche_mod

    class F:
        def __init__(self, s):
            self.critic_status = s

    monkeypatch.setattr(fiche_mod.Fiche, "model_validate_json", classmethod(
        lambda cls, txt: F(json.loads(txt)["critic_status"])))
    put(tmp_path, "W1")
    put(tmp_path, "W2", critic="failed")
    assert select_fiches(C, tmp_path, 2) == ["W2", "W3", "W4"]      # relecture à reprendre + 2 nouvelles
    assert select_fiches(C, tmp_path, 2, frozen=True) == ["W1", "W2"]  # session auditée : aucune nouvelle
    assert select_fiches(C, tmp_path, 2, reverify=True) == ["W1", "W2"]
    assert select_fiches(C, tmp_path, 3, force=True) == ["W1", "W2", "W3"]


def test_no_new_fiche_reason_is_shown():
    from sciforecast.api.app import explain_failure

    msg = "Aucune nouvelle fiche possible : 10 article(s) de la session sans fiche, dont 8 non ingéré(s)"
    assert explain_failure("x\n" + msg + "\n") == msg
