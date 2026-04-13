# Percorsi consentiti per i tool (sandbox sotto WORKSPACE_ROOT o cartella progetto)

import os
from pathlib import Path

from config import get_project_root


def get_workspace_root() -> Path:
    raw = (os.getenv("WORKSPACE_ROOT") or "").strip()
    if raw:
        return Path(raw).resolve()
    return get_project_root()


def resolve_safe_path(user_path: str) -> Path:
    """
    Risolve un percorso relativo o assoluto restando dentro la workspace.
    Solleva ValueError se si esce dalla sandbox.
    """
    root = get_workspace_root()
    p = Path(user_path)
    if not p.is_absolute():
        p = (root / p).resolve()
    else:
        p = p.resolve()
    try:
        p.relative_to(root)
    except ValueError as e:
        raise ValueError(
            f"Percorso non consentito (fuori dalla workspace): {user_path}"
        ) from e
    return p
