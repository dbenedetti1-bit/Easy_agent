"""
Gestione della "workspace" (sandbox) per i tool.

Perché serve:
- I tool operano sul filesystem: senza vincoli potrebbero leggere/modificare file
  ovunque sul computer.
- In un agente didattico vogliamo che i tool possano toccare SOLO la cartella di
  progetto (workspace), così gli esempi sono riproducibili e più sicuri.

Come funziona:
- `get_workspace_root()` determina la root (variabile d'ambiente WORKSPACE_ROOT,
  altrimenti la cartella del progetto).
- `resolve_safe_path()` risolve un path inserito dall'utente/modello e verifica
  che resti dentro la workspace. Se esce dalla sandbox, solleva ValueError.
"""

import os
from pathlib import Path

from config import get_project_root


def get_workspace_root() -> Path:
    """Ritorna la root della workspace (sandbox).

    Se WORKSPACE_ROOT è impostata, si usa quella; altrimenti si usa la root del
    progetto (dove si trova questo repository).
    """
    raw = (os.getenv("WORKSPACE_ROOT") or "").strip()
    if raw:
        return Path(raw).resolve()
    return get_project_root()


def resolve_safe_path(user_path: str) -> Path:
    """
    Risolve un percorso relativo o assoluto restando dentro la workspace.
    Solleva ValueError se si esce dalla sandbox.
    """
    # Nota didattica:
    # - i tool ricevono percorsi dall'utente *o* dal modello (via tool_calls).
    # - indipendentemente dalla sorgente, qui applichiamo la regola "dentro workspace".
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
