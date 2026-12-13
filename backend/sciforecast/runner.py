"""Exécution d'une commande de la CLI dans le processus, avec capture des messages d'erreur (stderr).
Utilisé par l'orchestrateur (traitements longs) et par les microservices. Un seul appel à la fois par
processus : la redirection de stderr est globale."""

import contextlib
import io
import sys
import threading

_LOCK = threading.Lock()


class _Tee(io.TextIOBase):
    """Copie ce qui est écrit vers un tampon tout en le laissant passer (journal du conteneur)."""

    def __init__(self, stream) -> None:
        self.stream, self.buffer_ = stream, io.StringIO()

    def write(self, s: str) -> int:
        self.buffer_.write(s)
        return self.stream.write(s)

    def flush(self) -> None:
        self.stream.flush()


def run_cli(argv: list[str]) -> tuple[int, str]:
    from .cli import main as cli_main  # import tardif : évite une dépendance circulaire au démarrage

    with _LOCK:
        tee = _Tee(sys.stderr)
        with contextlib.redirect_stderr(tee):
            code = cli_main(argv)
        return code, tee.buffer_.getvalue()
