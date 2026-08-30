# ControlPlane.ai — Windows & VS Code setup

This is a cleaned, Windows-ready copy of the hackathon project. It lets a
**target AI** answer the prompt, then sends that answer to a **judge AI** and
shows the P/C/R breakdown, final Trust Score, and routing decision in the
frontend.

## One-time prerequisite

Install **Python 3.11 or newer** from https://www.python.org/downloads/windows/.
During installation, select **Add python.exe to PATH**. Restart VS Code after
installing it.

## Run it in VS Code

1. Open this folder in VS Code.
2. Open the integrated PowerShell terminal.
3. Run:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\run.ps1
   ```

The script creates a fresh `.venv`, installs dependencies, creates `.env` if
needed, starts the API, and opens http://127.0.0.1:8000.

## Use a real external AI

The first run works in clearly labelled **offline demo mode**. For the intended
live flow, add your API key to `.env`:

```env
GROQ_API_KEY=your_real_key
# Optional: use two different models to make the "one AI checking another" story explicit.
TARGET_MODEL=openai/gpt-oss-120b
JUDGE_MODEL=openai/gpt-oss-120b
```

Then stop the server with `Ctrl+C` and run `./run.ps1` again. You may instead
configure `GROK_API_KEY`, or any OpenAI-compatible provider with
`LLM_API_KEY`, `LLM_BASE_URL`, and `LLM_MODEL`.

## What was fixed

- Removed the broken copied virtual environment (the original interpreter was
  denied access on this PC).
- Added a pinned VS Code interpreter setting for the new `.venv`.
- Added `.env` loading, so a key entered in `.env` actually reaches the app.
- Added a safe offline fallback instead of an API-key error page.
- Made model selection happen at request time, so `.env` and VS Code launch
  configuration are honoured.

## Verify after setup

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result: all tests pass. The frontend is at http://127.0.0.1:8000.
