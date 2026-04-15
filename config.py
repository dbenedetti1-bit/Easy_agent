"""
Configurazione dell'agente (caricata da `.env`).

Per studenti:
- Questo modulo centralizza i parametri "operativi" (modello Ollama, host, opzioni)
  e anche i limiti usati dai tool di lettura file.
- I limiti sono importanti perché l'output dei tool viene inserito nella history
  e quindi nel contesto che il modello deve processare.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Carica .env dalla cartella del progetto
_ROOT = Path(__file__).resolve().parent
load_dotenv(_ROOT / ".env")


def _env_str(key: str, default: str = "") -> str:
    v = os.getenv(key)
    return (v or default).strip()


def get_ollama_model() -> str:
    return _env_str("OLLAMA_MODEL", "qwen2.5:3b")


def get_ollama_host() -> str:
    return _env_str("OLLAMA_HOST", "http://127.0.0.1:11434")


def get_max_tool_rounds() -> int:
    try:
        return max(1, int(_env_str("MAX_TOOL_ROUNDS", "12")))
    except ValueError:
        return 12


def get_ollama_options() -> dict:
    # Opzioni passate a Ollama (chat); chiavi assenti = default del server/modello
    opts = {}
    t = _env_str("OLLAMA_TEMPERATURE")
    if t:
        try:
            opts["temperature"] = float(t)
        except ValueError:
            pass
    p = _env_str("OLLAMA_TOP_P")
    if p:
        try:
            opts["top_p"] = float(p)
        except ValueError:
            pass
    nctx = _env_str("OLLAMA_NUM_CTX")
    if nctx:
        try:
            v = int(nctx)
            if v >= 512:
                opts["num_ctx"] = v
        except ValueError:
            pass
    npred = _env_str("OLLAMA_NUM_PREDICT")
    if npred:
        try:
            v = int(npred)
            if v >= 1:
                opts["num_predict"] = v
        except ValueError:
            pass
    return opts


def get_tool_context_limits() -> dict:
    """
    Limiti (byte) dell'output dei tool di lettura testo.
    Aumentali se alzi OLLAMA_NUM_CTX e vuoi passare più testo nel contesto.
    """
    def _bytes(key: str, default: int) -> int:
        s = _env_str(key)
        if not s:
            return default
        try:
            return max(512, int(s))
        except ValueError:
            return default

    total = _bytes("TOOL_READ_ALL_MAX_TOTAL", 800_000)
    per_file = _bytes("TOOL_READ_ALL_MAX_PER_FILE", 200_000)
    if total < per_file:
        total = per_file
    return {
        "read_single_max_bytes": _bytes("TOOL_READ_MAX_BYTES", 400_000),
        "read_all_max_per_file": per_file,
        "read_all_max_total": total,
    }


def get_project_root() -> Path:
    return _ROOT
