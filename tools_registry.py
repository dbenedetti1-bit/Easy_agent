"""
Registro dei tool (auto-discovery).

Idea:
- Ogni file in `tools/` rappresenta un tool.
- Un tool è "valido" se espone:
  - `TOOL_SPEC`: descrizione + schema JSON degli argomenti (quello che vede l'LLM)
  - `run(...)`: funzione Python che esegue davvero l'azione (quello che esegue il programma)

Il modello riceve solo `TOOL_SPEC` (cioè l'elenco delle funzioni disponibili e i
parametri). Quando decide di usarne una, restituisce un `tool_call` con nome e
argomenti. L'associazione nome→funzione avviene qui tramite `handlers`.
"""

import importlib
import pkgutil
from typing import Any, Callable, Dict, List, Tuple

import tools as tools_pkg


def discover_tools() -> Tuple[List[Dict[str, Any]], Dict[str, Callable[..., str]]]:
    """Scansiona `tools/` e costruisce:

    - `ollama_tools`: lista di specifiche da passare a Ollama (`client.chat(..., tools=...)`)
    - `handlers`: mappa `{tool_name: run_function}` usata per eseguire i tool quando
      il modello produce `tool_calls`.
    """
    ollama_tools: List[Dict[str, Any]] = []
    handlers: Dict[str, Callable[..., str]] = {}
    modules = sorted(
        pkgutil.iter_modules(tools_pkg.__path__),
        key=lambda m: m.name,
    )
    for modinfo in modules:
        if modinfo.ispkg or modinfo.name.startswith("_"):
            continue
        mod = importlib.import_module(f"tools.{modinfo.name}")
        spec = getattr(mod, "TOOL_SPEC", None)
        run_fn = getattr(mod, "run", None)
        if spec is None or run_fn is None:
            continue
        name = spec.get("name")
        if not name:
            continue
        ollama_tools.append({"type": "function", "function": spec})
        handlers[name] = run_fn
    return ollama_tools, handlers
