# Agente didattico con Ollama (filesystem tools)

Progetto dimostrativo per un corso di **AI Engineering**: un agente da terminale che usa **Ollama in locale** e può chiamare **funzioni Python** (tool) per leggere e organizzare file nella cartella di lavoro. Pensato per studenti con poca o nessuna esperienza di programmazione.

## Requisiti

- [Python](https://www.python.org/) 3.10+ consigliato  
- [Ollama](https://ollama.com/) installato e in esecuzione  
- Dipendenze Python: `pip install -r requirements.txt`

## Avvio rapido

1. Clona o scarica il repository.
2. Copia `.env.template` in `.env` e modifica se serve (modello, host, workspace).
3. Installa dipendenze:

   ```bash
   pip install -r requirements.txt
   ```

4. Scarica un modello adatto al tool calling, ad esempio:

   ```bash
   ollama pull qwen2.5:3b
   ```

5. Dalla cartella del progetto:

   ```bash
   python agent.py
   ```

Su Windows, se `python` non è nel PATH, prova `py -3 agent.py`.

### Domande di prova (cartella `Partite/`)

Dopo l’avvio, chiedi ad esempio:

- «Nella cartella `Partite`, trova la partita chiamata *la partita del secolo*»
- «In quale partita Totti ha fatto il cucchiaio?»

L’agente dovrebbe usare i tool per leggere i `.txt` e rispondere in italiano.

## Struttura del progetto

| Percorso | Ruolo |
|----------|--------|
| `agent.py` | Loop principale: chat Ollama, esecuzione tool, output a terminale |
| `config.py` | Lettura variabili da `.env` |
| `workspace.py` | Sandbox: i path devono restare sotto `WORKSPACE_ROOT` (o cartella progetto) |
| `tools_registry.py` | Auto-discovery dei moduli in `tools/` |
| `tools/*.py` | Un file per tool: ogni modulo espone `TOOL_SPEC` e `run(...)` |
| `prompts.yaml` | System prompt e messaggi di supporto (niente prompt “hardcoded” nel codice principale) |
| `.env` / `.env.template` | Modello, host Ollama, limiti, eventuale API key |
| `Partite/` | File `.txt` di demo per esercitazioni in aula |

## Parametri di contesto e lunghezza risposta (`.env`)

Nel file `.env` (vedi `.env.template`) puoi regolare:

- **`OLLAMA_NUM_CTX`**: finestra di contesto in **token** (opzione Ollama `num_ctx`). Valori più alti permettono di tenere più **storico chat + risultati dei tool** nella stessa richiesta; consumano più RAM e tempo (soprattutto su CPU). Lasciare vuoto per il default del modello/server.
- **`OLLAMA_NUM_PREDICT`**: massimo **token generati** per ogni messaggio dell’assistente (`num_predict`). Aumentalo per risposte più lunghe (es. riassunti estesi). Vuoto = default del modello.
- **`TOOL_READ_MAX_BYTES`**, **`TOOL_READ_ALL_MAX_PER_FILE`**, **`TOOL_READ_ALL_MAX_TOTAL`**: quanti **byte** di testo i tool di lettura possono restituire. Se alzi `OLLAMA_NUM_CTX`, ha senso valutare di alzare anche questi limiti, così il contenuto dei file non viene troncato prima di entrare nel contesto; resta comunque un compromesso con le risorse della macchina.

## Come aggiungere un tool

1. Crea un nuovo file in `tools/`, ad esempio `tools/mio_tool.py`.
2. Definisci:
   - **`TOOL_SPEC`**: dizionario con `name`, `description`, `parameters` (schema JSON compatibile con Ollama).
   - **`run(...)`**: funzione Python che restituisce una **stringa** (testo per il modello).
3. All’avvio, `tools_registry.discover_tools()` importa automaticamente tutti i moduli che hanno **sia** `TOOL_SPEC` **sia** `run`, escludendo i nomi che iniziano con `_`.

Usa sempre `workspace.resolve_safe_path(...)` se tocchi il filesystem, così resti dentro la sandbox.

## Estendere il progetto con Cursor

- Chiedi a Cursor di creare un nuovo file in `tools/` seguendo gli esempi esistenti.
- Mantieni le regole del corso: niente classi, codice lineare, commenti brevi in italiano.
- Aggiorna `prompts.yaml` se il nuovo tool richiede istruzioni comportamentali (es. quando usarlo).
- Verifica in `.env` il modello e, se serve, aumenta `MAX_TOOL_ROUNDS` per compiti più lunghi.

## Modelli consigliati (Ollama, anche senza GPU)

### Scelta principale (CPU, piccolo, tool calling)

**`qwen2.5:3b`** (o varianti quantizzate disponibili in Ollama)

- Motivazione: ottimo rapporto tra **dimensione**, **istruzioni** e **multilingua** (italiano incluso). Su CPU è lento ma spesso ancora usabile per demo in aula; il tool calling con Ollama è generalmente più affidabile che su modelli ancora più piccoli.
- Comando: `ollama pull qwen2.5:3b`

### Alternative

- **`llama3.2:3b`**: alternativa leggera molto diffusa; utile se Qwen non soddisfa o non è disponibile.
- **`qwen2.5:7b` o `llama3.1:8b`**: se la macchina regge più RAM/tempo CPU, spesso **migliorano** stabilità del ragionamento multi-step e delle chiamate ai tool.

Non esiste un modello “perfetto” per tutti i PC: la scelta finale dipende da RAM, pazienza in inferenza CPU e dalla qualità desiderata.

## Lingua (italiano vs inglese)

- **Prompt e interfaccia**: **italiano** (allineato al corso e ai file demo).
- **Modello**: **Qwen 2.5** gestisce bene l’italiano; non è obbligatorio passare all’inglese per questo caso d’uso. Se usi modelli fortemente anglocentrici e vedi errori, puoi provare prompt in inglese solo come esperimento didattico.

## Architettura del loop (modelli “piccoli” e tool)

Problema: alcuni modelli, dopo i tool, **non scrivono** una risposta finale all’utente (si “fermano” o ripetono pattern strani).

Strategia usata qui:

1. **Messaggi standard**: `system` + history + `user`; dopo i tool si aggiungono messaggi `role: "tool"` con il risultato in chiaro.
2. **Ripetizione controllata**: finché il modello emette `tool_calls`, si eseguono i tool e si rimanda il contesto al modello (con limite `MAX_TOOL_ROUNDS`).
3. **Nudge** (da `prompts.yaml`): se il modello restituisce una risposta **vuota** senza tool, si aggiunge un messaggio utente sintetico che impone la **risposta finale in italiano**.
4. **Passaggio di sintesi senza tool**: se si esauriscono i round o troppe risposte vuote, l’ultima chiamata **non** passa l’elenco `tools`, così il modello tende a produrre solo testo di chiusura (più stabile sui modelli piccoli).

In `prompts.yaml`, il system prompt ribadisce esplicitamente: *dopo i tool devi sempre rispondere all’utente*.

## Memoria esterna: serve?

Per questa lezione **non è obbligatoria**.

- **Memoria di sessione**: è già la lista `history` in RAM durante l’esecuzione di `agent.py` (contesto multi-turno tra una domanda e l’altra).
- **Memoria persistente** (file JSON, SQLite, vector DB): utile se vuoi progetti più lunghi (portfolio, ricerca su molte lezioni). Aggiunge complessità (privacy, path, dimensioni). Per una prima demo si consiglia di restare **stateless tra un riavvio e l’altro**, oppure di salvare solo un riassunto manuale come esercizio avanzato.

## Pubblicare il progetto su GitHub

Profilo di riferimento: [github.com/dbenedetti1-bit](https://github.com/dbenedetti1-bit).

1. **Prima** crea il repository **sul sito GitHub** (altrimenti `git push` risponde `Repository not found`): apri [github.com/new](https://github.com/new), scegli un nome (es. `Easy_agent_01`), lascia il repo **vuoto** (nessun README, nessuna licenza, nessun `.gitignore` generato dal sito), poi **Create repository**.
2. Nella cartella del progetto, collega il remoto **con lo stesso nome** che hai appena creato e invia il branch `main`:

   ```bash
   git remote add origin https://github.com/dbenedetti1-bit/Easy_agent_01.git
   git push -u origin main
   ```

   Se hai già eseguito `git remote add origin ...` con un URL sbagliato, **non** ripetere `add`: correggi con:

   ```bash
   git remote set-url origin https://github.com/dbenedetti1-bit/Easy_agent_01.git
   git remote -v
   git push -u origin main
   ```

   Sostituisci `Easy_agent_01` nell’URL se sul sito hai creato il repo con un altro nome (es. `Easy_agent`).

**Se compare ancora `Repository not found`:** il repo non esiste ancora, oppure l’URL non coincide col nome reale; in rari casi GitHub mostra lo stesso messaggio se **non sei autenticato** (HTTPS con password non più accettata: usa un **Personal Access Token** o `gh auth login`).

   Con **GitHub CLI** (`gh`), da questa cartella:

   ```bash
   gh repo create Easy_agent_01 --public --source=. --remote=origin --push
   ```

   (Cambia il nome del repository se preferisci un altro identificatore.)

3. **Cosa è nel repository**: codice, `prompts.yaml`, `.env.template`, `README.md`, cartella **`Partite/`** con i `.txt` di esempio. **Non** vengono tracciati `.env`, `venv/`, log `debug-*.log` e (per default) la cartella locale **`Files/`** se la usi solo come dati personali; per versionarla, rimuovi `Files/` da `.gitignore`.

## Sicurezza e buone pratiche

- **Non committare `.env`**: contiene configurazione e possibili segreti (`API_KEY` è riservato a estensioni future). Su GitHub va solo **`.env.template`**.
- **Sandbox**: `WORKSPACE_ROOT` limita dove i tool possono agire. In demo, lascia la default (cartella progetto) o imposta un percorso dedicato in sola lettura se non vuoi rinominare file per errore.
- **Tool pericolosi**: in ambiente didattico evitare tool che eseguono comandi di shell o cancellano dati senza conferma.

## Licenza e uso didattico

Uso libero per lezione e laboratorio; adatta i testi in `Partite/` e i prompt secondo il programma del corso.
