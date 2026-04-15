"""
Tool: read_all_txt_in_directory

Cosa fa:
- Legge tutti i file `.txt` presenti in una cartella (solo quel livello, non ricorsivo).
- Restituisce un blocco unico con intestazioni, utile per dare "contesto" al modello.

Scelte progettuali (didattiche):
- Limiti per-file e totali: proteggono il contesto dell'LLM (evita output enormi).
- Decodifica con `errors="replace"` quando tronchiamo: meglio testo parziale che errore.
- `resolve_safe_path`: vincola l'accesso alla sola workspace (sandbox).
"""

from config import get_tool_context_limits
from workspace import resolve_safe_path

TOOL_SPEC = {
    "name": "read_all_txt_in_directory",
    "description": (
        "Legge tutti i file con estensione .txt in una cartella (solo quel livello, non sottocartelle) "
        "e restituisce i contenuti con intestazione per file, per analisi semantiche."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Percorso della cartella da leggere, dentro la workspace.",
            }
        },
        "required": ["path"],
    },
}


def run(path: str) -> str:
    lim = get_tool_context_limits()
    max_per_file = lim["read_all_max_per_file"]
    max_total = lim["read_all_max_total"]

    # Sandbox: impedisce letture fuori dalla workspace.
    d = resolve_safe_path(path)
    if not d.exists():
        return f"ERRORE: cartella non trovata: {path}"
    if not d.is_dir():
        return f"ERRORE: non è una cartella: {path}"
    txts = sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".txt")
    if not txts:
        return "Nessun file .txt in questa cartella."
    parts = []
    total = 0
    for p in txts:
        size = p.stat().st_size
        cap = min(size, max_per_file)
        if cap < size:
            raw = p.read_bytes()[:max_per_file]
            try:
                chunk = raw.decode("utf-8", errors="replace")
            except Exception:
                chunk = "(contenuto non decodificabile)"
            body = chunk + f"\n[TRONCATO: file originale {size} byte]"
        else:
            try:
                body = p.read_text(encoding="utf-8")
            except OSError as e:
                body = f"(lettura fallita: {e})"
        block = f"===== {p.name} =====\n{body}\n"
        total += len(block.encode("utf-8"))
        if total > max_total:
            parts.append(
                f"[STOP: limite totale {max_total} byte superato; "
                f"alcuni file .txt non sono stati inclusi]"
            )
            break
        parts.append(block)
    return "\n".join(parts)
