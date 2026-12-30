"""Exécution d'une commande de la CLI dans le processus, avec capture des messages d'erreur (stderr).
Utilisé par l'orchestrateur (traitements longs) et par les microservices. Un seul appel à la fois par
processus : la redirection de stderr est globale."""

import contextlib
import io
import logging
import sys
import threading

_LOCK = threading.Lock()
log = logging.getLogger(__name__)


class _Tee(io.TextIOBase):
    """Copie ce qui est écrit vers un tampon tout en le laissant passer (journal du conteneur)."""

    def __init__(self, stream) -> None:
        self.stream, self.buffer_ = stream, io.StringIO()

    def write(self, s: str) -> int:
        self.buffer_.write(s)
        return self.stream.write(s)

    def flush(self) -> None:
        self.stream.flush()


from collections.abc import Callable


def capture_stderr(fn: Callable[[], int]) -> tuple[int, str]:
    """Une exception de l'étape devient un échec de l'étape (code 1, message lisible), pas une erreur 500 du
    service : sinon l'orchestrateur la prendrait pour une panne et ouvrirait le disjoncteur."""
    with _LOCK:
        tee = _Tee(sys.stderr)
        with contextlib.redirect_stderr(tee):
            try:
                code = fn()
            except Exception as exc:  # noqa: BLE001 - rapportée à l'orchestrateur avec la trace dans le journal
                log.exception("étape en échec")
                print(f"Erreur inattendue : {type(exc).__name__} : {str(exc)[:300]}", file=sys.stderr)
                code = 1
        return code, tee.buffer_.getvalue()


def run_cli(argv: list[str]) -> tuple[int, str]:
    from .cli import main as cli_main  # import tardif : évite une dépendance circulaire au démarrage

    return capture_stderr(lambda: cli_main(argv))
