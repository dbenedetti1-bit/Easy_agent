"""
Tool: list_directory

Cosa fa:
- Elenca (non ricorsivamente) i nomi di file e sottocartelle in una directory.

Nota didattica sul tool calling:
- `TOOL_SPEC` è la "firma" che viene mostrata al modello (nome + descrizione + parametri).
- `run(...)` è il codice Python che viene eseguito *davvero* quando, in `agent.py`,
  il modello produce un `tool_call` con `name="list_directory"`.
"""

from workspace import resolve_safe_path

TOOL_SPEC = {
    "name": "list_directory",
    "description": "Elenca nomi di file e cartelle in una directory (non ricorsivo).",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Percorso della directory, relativo alla workspace o assoluto consentito.",
            }
        },
        "required": ["path"],
    },
}


def run(path: str) -> str:
    # `resolve_safe_path` impedisce che il tool esca dalla workspace (sandbox).
    d = resolve_safe_path(path)
    if not d.exists():
        return f"ERRORE: la cartella non esiste: {path}"
    if not d.is_dir():
        return f"ERRORE: non è una cartella: {path}"
    names = sorted(p.name for p in d.iterdir())
    if not names:
        return "(cartella vuota)"
    return "\n".join(names)
