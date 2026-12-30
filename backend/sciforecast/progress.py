"""Progression d'une étape longue, écrite dans le dossier de la session et lue par l'orchestrateur.

Fichiers : data/corpus/<session>/progress.json (collecte), data/fiches/<session>/progress.json,
data/synthesis/<session>/progress.json. Chaque écriture remplace le fichier en entier (os.replace) : le lecteur ne
voit jamais un fichier à moitié écrit. La progression est facultative : une erreur d'écriture n'arrête pas l'étape.
"""

import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

FILE = "progress.json"


def write(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({**data, "updated_at": datetime.now(timezone.utc).isoformat()}), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def writer(path: Path) -> Callable[[dict], None]:
    return lambda data: write(path, data)


def read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
