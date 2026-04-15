"""
Tool: read_text_file

Cosa fa:
- Legge un singolo file di testo (UTF-8) dentro la workspace.
- Applica un limite di dimensione per evitare di riempire il contesto del modello.

Per studenti:
- il modello "vede" solo `TOOL_SPEC` e può richiedere questo tool.
- il programma esegue `run(...)` e poi incolla il risultato in un messaggio `role="tool"`.
"""

from config import get_tool_context_limits
from workspace import resolve_safe_path

TOOL_SPEC = {
    "name": "read_text_file",
    "description": "Legge il contenuto completo di un file di testo (UTF-8).",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Percorso del file .txt o altro testo, dentro la workspace.",
            }
        },
        "required": ["path"],
    },
}


def run(path: str) -> str:
    # Limite anti-overflow: evitare output troppo grande nel contesto LLM.
    max_bytes = get_tool_context_limits()["read_single_max_bytes"]
    # Sandbox: impedisce accessi fuori dalla workspace.
    p = resolve_safe_path(path)
    if not p.exists():
        return f"ERRORE: file non trovato: {path}"
    if not p.is_file():
        return f"ERRORE: non è un file: {path}"
    size = p.stat().st_size
    if size > max_bytes:
        return (
            f"ERRORE: file troppo grande ({size} byte, max {max_bytes}). "
            "Chiedi un file più piccolo o un estratto."
        )
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "ERRORE: il file non è UTF-8 leggibile come testo."
    return f"--- File: {p.name} ---\n{text}"
