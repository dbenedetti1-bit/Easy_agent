# Auto-discovery dei tool: ogni modulo in tools/ con TOOL_SPEC e run() viene registrato

import importlib
import pkgutil
from typing import Any, Callable, Dict, List, Tuple

import tools as tools_pkg


def discover_tools() -> Tuple[List[Dict[str, Any]], Dict[str, Callable[..., str]]]:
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
