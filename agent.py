"""
Agente conversazionale da terminale con Ollama + tool sul filesystem.

Obiettivo didattico (lettura guidata):
- questo file gestisce il ciclo di chat e decide *quando* eseguire i tool locali
  (es. leggere file, elencare directory, rinominare file) richiesti dal modello.
- i tool vengono esposti al modello tramite "tool specs" (JSON schema) e vengono
  eseguiti solo se il modello restituisce esplicitamente `tool_calls`.

Punto chiave per studenti:
- il modello NON esegue codice. Può solo *chiedere* di chiamare una funzione/tool.
- la decisione operativa è nel loop `run_chat_turn`: se compaiono `tool_calls`,
  il programma chiama davvero i tool e poi rimanda i risultati al modello.
"""

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import ollama
import yaml

import config
import tools_registry
from workspace import get_workspace_root


def _response_message(resp: Any) -> Any:
    if isinstance(resp, dict):
        return resp.get("message")
    return getattr(resp, "message", None)


def _load_prompts() -> Dict[str, str]:
    path = _ROOT / "prompts.yaml"
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return {
        "system": (data.get("system") or "").strip(),
        "nudge_after_tools": (data.get("nudge_after_tools") or "").strip(),
        "finalize_instruction": (data.get("finalize_instruction") or "").strip(),
        "nudge_force_tools": (data.get("nudge_force_tools") or "").strip(),
    }


def _msg_to_dict(msg: Any) -> Dict[str, Any]:
    """Normalizza il messaggio di Ollama in un dizionario Python.

    Ollama può restituire oggetti Pydantic o dict: qui convertiamo tutto in un
    formato uniforme (`role`, `content`, eventuali `tool_calls`).
    """
    if msg is None:
        return {}
    if isinstance(msg, dict):
        return msg
    if hasattr(msg, "model_dump"):
        return msg.model_dump()
    role = getattr(msg, "role", None)
    content = getattr(msg, "content", None)
    tool_calls = getattr(msg, "tool_calls", None)
    out: Dict[str, Any] = {"role": role, "content": content}
    if tool_calls is not None:
        out["tool_calls"] = tool_calls
    return out


def _tool_call_to_dict(tc: Any) -> Dict[str, Any]:
    """Normalizza un tool call in un dict con campi stabili.

    I tool call possono arrivare come dict o come oggetti (dipende dal client).
    Noi estraiamo sempre almeno `function.name` e `function.arguments`.
    """
    if isinstance(tc, dict):
        return dict(tc)
    if hasattr(tc, "model_dump"):
        return tc.model_dump()
    fn = getattr(tc, "function", None)
    if fn is not None and not isinstance(fn, dict):
        fn = _tool_call_to_dict(fn)
    out: Dict[str, Any] = {
        "function": fn
        or {
            "name": getattr(tc, "name", None),
            "arguments": getattr(tc, "arguments", None),
        }
    }
    tid = getattr(tc, "id", None)
    if tid:
        out["id"] = tid
    return out


def _parse_arguments(raw: Any) -> Dict[str, Any]:
    """Parsa gli argomenti del tool call.

    In molti protocolli (incluso quello tool/function calling) gli argomenti
    arrivano come stringa JSON: qui li convertiamo in dict per chiamare `run()`.
    Se il parsing fallisce, ritorniamo `{}` per evitare crash (il tool darà errore
    di argomenti non validi).
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return {}
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            return {}
    return {}


def _print_separator(title: str) -> None:
    line = "─" * min(60, max(20, len(title) + 4))
    print(f"\n{line}\n{title}\n{line}")


def _execute_tool_calls(
    tool_calls: List[Any],
    handlers: Dict[str, Callable[..., str]],
) -> List[Dict[str, Any]]:
    """Esegue realmente i tool richiesti dal modello.

    Importante: qui avviene il passaggio "testo → azione".
    - Il modello propone uno o più tool call (nome tool + argomenti).
    - Il programma verifica che il tool esista (`handlers`) e poi chiama la
      funzione Python corrispondente.
    - Il risultato viene impacchettato come messaggio `role="tool"` e rimandato
      al modello nel turno successivo, così può continuare il ragionamento.
    """
    tool_messages: List[Dict[str, Any]] = []
    for tc in tool_calls:
        d = _tool_call_to_dict(tc)
        fn = d.get("function") or {}
        name = fn.get("name") or ""
        args = _parse_arguments(fn.get("arguments"))
        _print_separator(f"TOOL → {name}")
        print(f"Argomenti: {json.dumps(args, ensure_ascii=False, indent=2)}")
        if name not in handlers:
            result = f"ERRORE: tool sconosciuto: {name}"
        else:
            try:
                result = handlers[name](**args)
            except TypeError as e:
                result = f"ERRORE: argomenti non validi per {name}: {e}"
            except Exception as e:
                result = f"ERRORE durante {name}: {e}"
        print(f"Risultato:\n{result}\n")
        tool_messages.append({"role": "tool", "content": result, "name": name})
    return tool_messages


def _assistant_has_text(msg: Dict[str, Any]) -> bool:
    c = msg.get("content")
    return isinstance(c, str) and bool(c.strip())


def _normalize_tool_calls(msg: Dict[str, Any]) -> Optional[List[Any]]:
    """Ritorna la lista di tool calls se presenti, altrimenti None."""
    tc = msg.get("tool_calls")
    if not tc:
        return None
    return list(tc)


def _last_user_content(messages: List[Dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            return c.strip() if isinstance(c, str) else ""
    return ""


def _should_nudge_force_tools(user_text: str, assistant_text: str) -> bool:
    """True se l'assistente sembra rifiutare o pianifica tool nel testo senza tool_calls (vedi log debug)."""
    a = (assistant_text or "").lower()
    u = (user_text or "").lower()
    mentions_tool_by_name = any(
        name in a
        for name in (
            "read_all_txt_in_directory",
            "read_all_txt",
            "read_text_file",
            "list_directory",
            "rename_file",
        )
    )
    sounds_like_refusal = any(
        p in a
        for p in (
            "non posso eseguire",
            "non ho accesso",
            "non ho i contenuti",
            "non posso leggere",
            "non posso usare",
            "non posso utilizzare",
            "mi serve chiamare",
            "avrei bisogno di leggere",
            "dovrei leggere",
            "vorrei leggere",
            "non posso eseguire questa operaz",
        )
    )
    user_likely_needs_files = any(
        k in u
        for k in (
            "partit",
            "partite",
            "file",
            ".txt",
            "txt",
            "directory",
            "cartella",
            "leggi",
            "contenut",
            "cucchiaio",
            "totti",
            "stadio",
            "calcio",
        )
    )
    if mentions_tool_by_name:
        return True
    if user_likely_needs_files and sounds_like_refusal:
        return True
    if user_likely_needs_files and ("tool" in a or "strument" in a) and any(
        w in a for w in ("leggere", "leggi", "accedere", "contenut")
    ):
        return True
    return False


def run_chat_turn(
    client: ollama.Client,
    model: str,
    messages: List[Dict[str, Any]],
    ollama_tools: List[Dict[str, Any]],
    handlers: Dict[str, Callable[..., str]],
    prompts: Dict[str, str],
    max_rounds: int,
    options: Dict[str, Any],
) -> None:
    """
    Loop: modello → eventuali tool → di nuovo modello.
    Gestisce modelli piccoli: nudge se manca testo, pass finale senza tool se si supera il limite.
    """
    round_idx = 0
    empty_nudges = 0
    max_empty_nudges = 3
    tool_force_nudges = 0
    max_tool_force_nudges = 2

    while round_idx < max_rounds:
        round_idx += 1
        kwargs: Dict[str, Any] = {"model": model, "messages": messages}
        if options:
            kwargs["options"] = options
        if ollama_tools:
            kwargs["tools"] = ollama_tools
        # 1) Chiamiamo il modello con la history (e la lista dei tool disponibili).
        #    Nota: dare i tool al modello NON significa che vengano eseguiti:
        #    significa solo che il modello *può scegliere* di produrre `tool_calls`.
        resp = client.chat(**kwargs)
        raw_msg = _response_message(resp)
        msg = _msg_to_dict(raw_msg)
        tool_calls = _normalize_tool_calls(msg)

        if tool_calls:
            empty_nudges = 0
            # 2) QUI il modello ha deciso di usare un tool.
            #    Il segnale non è nel testo, ma nel campo strutturato `tool_calls`.
            #    A questo punto l'esecuzione passa dal modello al nostro programma,
            #    che chiamerà funzioni Python locali.
            #
            # Salviamo il messaggio dell'assistente (con i tool_calls) nella history,
            # così il "tracciato" conversazionale resta completo e riproducibile.
            messages.append(
                {
                    "role": "assistant",
                    "content": msg.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            # 3) Eseguiamo davvero i tool e aggiungiamo i loro risultati alla history.
            #    Nel giro successivo il modello leggerà questi risultati e produrrà
            #    una risposta finale o ulteriori tool_calls.
            new_tool_msgs = _execute_tool_calls(tool_calls, handlers)
            messages.extend(new_tool_msgs)
            continue

        if _assistant_has_text(msg):
            text = (msg.get("content") or "").strip()
            nudge_force = (prompts.get("nudge_force_tools") or "").strip()
            last_u = _last_user_content(messages)
            if (
                nudge_force
                and tool_force_nudges < max_tool_force_nudges
                and _should_nudge_force_tools(last_u, text)
            ):
                tool_force_nudges += 1
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": nudge_force})
                continue

            messages.append({"role": "assistant", "content": text})
            _print_separator("RISPOSTA")
            print(text + "\n")
            return

        # Risposta vuota senza tool: evita loop infinito su modelli piccoli
        empty_nudges += 1
        if empty_nudges > max_empty_nudges:
            break
        messages.append({"role": "user", "content": prompts["nudge_after_tools"]})
        continue

    # Limite round o troppe risposte vuote: sintesi senza elenco tool (più stabile)
    _print_separator("ATTENZIONE")
    print(
        "Limite di passaggi raggiunto oppure risposte vuote ripetute. "
        "Eseguo un passaggio solo testuale di sintesi.\n"
    )
    messages.append({"role": "user", "content": prompts["finalize_instruction"]})
    fin_kwargs: Dict[str, Any] = {"model": model, "messages": messages}
    if options:
        fin_kwargs["options"] = options
    resp = client.chat(**fin_kwargs)
    msg = _msg_to_dict(_response_message(resp))
    text = (msg.get("content") or "").strip() or "(nessuna risposta dal modello)"
    messages.append({"role": "assistant", "content": text})
    _print_separator("RISPOSTA")
    print(text + "\n")


def main() -> None:
    prompts = _load_prompts()
    ollama_tools, handlers = tools_registry.discover_tools()
    model = config.get_ollama_model()
    host = config.get_ollama_host()
    max_rounds = config.get_max_tool_rounds()
    options = config.get_ollama_options()

    client = ollama.Client(host=host)
    ws = get_workspace_root()

    print(
        f"\n=== Agente didattico (Ollama) ===\n"
        f"Modello: {model}\n"
        f"Workspace: {ws}\n"
        f"Tool registrati: {', '.join(sorted(handlers.keys()))}\n"
        f"Comandi: esci | quit per uscire\n"
    )

    history: List[Dict[str, Any]] = [{"role": "system", "content": prompts["system"]}]

    while True:
        try:
            user_line = input("Tu> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nArrivederci.\n")
            break
        if not user_line:
            continue
        low = user_line.lower()
        if low in ("quit", "esci", "exit", "q"):
            print("Arrivederci.\n")
            break
        history.append({"role": "user", "content": user_line})
        run_chat_turn(
            client=client,
            model=model,
            messages=history,
            ollama_tools=ollama_tools,
            handlers=handlers,
            prompts=prompts,
            max_rounds=max_rounds,
            options=options,
        )
        # La history contiene già system, user, assistant, tool; ok per contesto multi-turno


if __name__ == "__main__":
    main()
