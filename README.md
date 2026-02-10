# OmniAgent — Do Anything Safely

Local AI assistant using **Gemini 3** to plan tasks and a **safe executor** to run them on your machine. The AI only plans; execution is sandboxed and whitelisted. Hackathon-ready with multimodal input (text, voice, screenshot).

## Architecture

- **Planner** (`planner/gemini_planner.py`): Sends user request (and optional image) to Gemini 3, returns structured JSON task plan.
- **Validator** (`safety/validator.py`): Ensures every task uses a whitelisted action and safe arguments; blocks dangerous paths and URLs.
- **Executor** (`executor/task_executor.py`): Runs validated tasks sequentially; all actions implemented safely; logs everything.
- **Multimodal** (`multimodal/`): Optional voice input (speech-to-text) and screenshot capture for “describe what you see” flows.

## Constraints & Safety

- Gemini 3 is used **only for planning**; it never executes anything.
- Execution is done by a **whitelisted task executor**.
- Tasks are **validated** before execution; unknown or unsafe actions are blocked.
- All actions are **logged** with timestamps in `logs/`.

## Supported Actions (Whitelist)

| Category | Actions |
|----------|---------|
| **File** | `LIST_FILES`, `MOVE_FILE`, `COPY_FILE`, `RENAME_FILE`, `DELETE_FILE`, `CREATE_DIRECTORY` |
| **Apps** | `RUN_SCRIPT`, `OPEN_APP` |
| **Web** | `OPEN_URL`, `DOWNLOAD_FILE`, `UPLOAD_FILE` |
| **AI** | `GENERATE_SUMMARY`, `GENERATE_TEXT`, `TRANSLATE_TEXT`, `ANALYZE_DATA` |
| **Email** | `SEND_EMAIL` |

New actions can be added via the schema, validator, and executor (or plugins).

## Project Structure

```
omniagent/
├── app.py               # GUI app (all OS) — run this for the interface
├── main.py              # CLI entry: input -> plan -> validate -> execute
├── run_app.bat          # Windows: double-click to open GUI
├── run_app.sh           # macOS/Linux: ./run_app.sh to open GUI
├── planner/
│   └── gemini_planner.py
├── executor/
│   └── task_executor.py
├── schema/
│   └── task_schema.py
├── safety/
│   └── validator.py
├── logs/                # Execution and audit logs
├── multimodal/
│   ├── voice_input.py
│   └── screenshot_input.py
├── plugins/             # Optional task modules
└── README.md
```

## Setup

1. **Python 3.10+** (tkinter is included on Windows and macOS; on Linux you may need `sudo apt install python3-tk`)

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **API key** is set in the code. Override with env `GEMINI_API_KEY` if you prefer.

4. **Optional (multimodal)**
   - Voice: `pip install SpeechRecognition pyaudio`
   - Screenshot: `pip install mss pillow`
   - Download: `pip install requests` (for DOWNLOAD_FILE / UPLOAD_FILE)

## How to Run

### GUI app (all OS) — recommended

- **Windows:** Double-click `run_app.bat` or run `python app.py` in a terminal.
- **macOS / Linux:** In a terminal run `./run_app.sh` or `python3 app.py` (make `run_app.sh` executable first: `chmod +x run_app.sh`).

The window has a text box for your request and a **Run** button; output appears in the log area below.

### CLI

**Windows (PowerShell):**
```powershell
cd "c:\path\to\omniagent"
python main.py "List files in the current directory"
python main.py
```

**macOS / Linux:**
```bash
cd /path/to/omniagent
python3 main.py "List files in the current directory"
python3 main.py
```

## Demo Example

**User request:**  
*"Organize all PDFs, summarize new emails, translate summary to French, and email it to manager."*

**Flow:**

1. User runs:  
   `python main.py "Organize all PDFs, summarize new emails, translate summary to French, and email it to manager."`

2. **Planner** calls Gemini 3 and receives a JSON plan, e.g.:
   - `LIST_FILES` (e.g. directory where PDFs live)
   - `CREATE_DIRECTORY` (e.g. `PDFs`)
   - `MOVE_FILE` (each PDF into `PDFs`)
   - `GENERATE_SUMMARY` (content representing “new emails” — e.g. from a file or placeholder text)
   - `TRANSLATE_TEXT` (summary, target_language: French)
   - `SEND_EMAIL` (to: manager, subject, body: translated summary)

3. **Validator** checks: all actions whitelisted, paths/URLs/args safe.

4. **Executor** runs each task in order; success/failure and details go to the CLI and to `logs/executor.log`.

5. **Output:** Validated JSON → executor runs tasks → logs produced; user sees results in terminal and in `logs/`.

**Note:** “Summarize new emails” requires some source of email content (e.g. a file or integration). The planner can emit `GENERATE_SUMMARY` with content from a path or previous step; you can plug in a real email source later. Email sending works when `SMTP_USER` and `SMTP_PASS` (and optionally `SMTP_HOST`, `SMTP_PORT`) are set.

## Adding New Actions

1. **Schema** (`schema/task_schema.py`): Add the action to the `ActionType` enum.
2. **Validator** (`safety/validator.py`): Add validation for the new action’s arguments.
3. **Executor** (`executor/task_executor.py`): Implement the action in `_execute_task` and a dedicated `_action_name` method.
4. **Planner** (`planner/gemini_planner.py`): Extend the prompt’s `ACTION_SPEC` and argument list so Gemini can output the new action.

## Logs

- Execution and errors: `logs/executor.log`
- Screenshots (when using `--screenshot`): `logs/screenshot.png`

## License

MIT.
