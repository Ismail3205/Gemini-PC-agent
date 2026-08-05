[ **English** | [Русский](./README_RU.md) ]

---
# Gemini PC Agent

Desktop AI agent for Windows with a window interface (CustomTkinter).
Connects to Gemini (Google AI Studio key) and through function calling
gets access to the PC's file system and command line.

## Quick Start

1.  Python 3.10+ must be installed and added to PATH.

2.  In the project folder:

        pip install -r requirements.txt

3.  Get an API key: https://aistudio.google.com/apikey

4.  Run `run.bat` (or `python gui_agent.py`).

    On the first launch, a window will appear asking you to enter the
    API key --- it will be saved in `config.json` next to the script
    (personal file, do not upload it anywhere).

## Build a real .exe

This is the finished application --- one click, no console, Python is
not required on the target machine.

    build_exe.bat

It builds `dist\GeminiPCAgent\GeminiPCAgent.exe`.

## How it works

Each message is sent to Gemini together with six functions: `read_file`,
`write_file`, `list_dir`, `run_command`, `list_presets`, `run_preset`.
The model decides which function to call, the agent executes it locally,
and sends the result back. This process is called **function calling**.

## Settings

The Settings button opens a panel with API key, model, confirmations,
command timeout, output limit, logs, and system prompt.

## Custom .bat Presets

Place `.bat` files into the `presets/` folder.

``` bat
@echo off
REM description: Show disk space usage
wmic logicaldisk get caption,size,freespace
```

## Console Version (Optional)

Use `run_cli.bat` or `python agent.py` for terminal mode.

## Known Limitations

-   GUI testing was limited because the build environment had no real
    Windows display.
-   There is no hard blocklist for dangerous commands.
-   Only one chat works at a time and history is not saved.

## What Can Be Added Next

-   Dangerous command pattern blocklist
-   Sandbox working folder restriction
-   Conversation history saving
-   Custom `.ico` for `.exe`