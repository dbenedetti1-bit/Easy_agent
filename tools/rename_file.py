# Rinomina un file (stessa directory o percorso completo, sempre dentro la workspace)

from pathlib import Path

from workspace import resolve_safe_path

TOOL_SPEC = {
    "name": "rename_file",
    "description": "Rinomina un file esistente. Sorgente e destinazione devono stare nella workspace.",
    "parameters": {
        "type": "object",
        "properties": {
            "old_path": {
                "type": "string",
                "description": "Percorso del file da rinominare.",
            },
            "new_path": {
                "type": "string",
                "description": "Nuovo percorso o nuovo nome file (es. cartella/nuovo_nome.txt).",
            },
        },
        "required": ["old_path", "new_path"],
    },
}


def run(old_path: str, new_path: str) -> str:
    src = resolve_safe_path(old_path)
    dst = resolve_safe_path(new_path)
    if not src.exists():
        return f"ERRORE: file sorgente non trovato: {old_path}"
    if not src.is_file():
        return f"ERRORE: la sorgente non è un file: {old_path}"
    if dst.exists():
        return f"ERRORE: esiste già un file/cartella con destinazione: {new_path}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return f"OK: rinominato in {dst}"
