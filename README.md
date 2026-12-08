# InputHog

Minimal kernel-mode input injection prototype. Mouse movement only.

## Prerequisites

- **Windows 10/11** (x64)
- **Visual Studio** with **Windows Driver Kit (WDK)** (for driver)
- **Test signing** enabled: `bcdedit /set testsigning on` (reboot required)
- **Python 3** (for controller)

---

## Build Driver

1. Open `InputHog.sln` in Visual Studio
2. Select **x64** platform, **Release** or **Debug**
3. Build Solution (F7)

Output: `driver/bin/x64/Release/InputHog.sys` (or Debug)

After pulling driver/shared changes, rebuild and reinstall/restart the driver service so controller and driver IOCTL contracts stay in sync.

---

## Build Control App (GUI)

```cmd
cd controller
python build.py --mode release --install-deps
```

Output: `controller/dist/InputHogControl.exe` (single executable)

On macOS, equivalent shortcut:

```bash
cd controller
./build.sh
```

Debug build:

```cmd
cd controller
python build.py --mode debug --install-deps
```

### Download pre-built app (GitHub Actions)

Push to `main` or run the workflow manually: **Actions** → **Build Controller Apps** → **Run workflow**.
Artifacts:
- `InputHogControl-Windows` (`.exe`)
- `InputHogControl-macOS` (macOS binary)

---

## Install & Run

### One-command setup (recommended)

Run in **elevated PowerShell** from repo root:

```powershell
.\setup-windows.ps1 -EnableTestSigning
```

This will:
- enable test-signing (if needed),
- install/update and start the `InputHog` driver service,
- launch `InputHogControl.exe`.

If test-signing was just enabled, reboot once, then run the script again.

### 1. Enable test signing (once)

```cmd
bcdedit /set testsigning on
```
Reboot.

### 2. Install driver (once)

```cmd
sc create InputHog type= kernel binPath= "C:\full\path\to\driver\bin\x64\Release\InputHog.sys"
sc start InputHog
```

### 3. Run the app

Right-click `InputHogControl.exe` → **Run as administrator**.

**Paint test:** Open Paint, run the app, click **Test Square** or **Test Circle**. The cursor should move without touching the mouse.
Use **Refresh** to see backend status details (Windows: callback/counters/NTSTATUS, macOS: availability/trust/open state).

---

## Unload Driver

```cmd
sc stop InputHog
sc delete InputHog
```

---

## Debugging

**When errors occur and you can't see what's happening:**

1. **Debug build** (console window shows tracebacks):
   ```cmd
   cd controller
   python build.py --mode debug --install-deps
   ```
   Run `dist/InputHogControl-Debug.exe` — a console window will appear with error output.

2. **Log file** — All errors are also written to `inputhog_debug.log` (next to the exe).

3. **Run from source** — Use `python app.py` to see output in the terminal.

4. **Vision stream preview** — Click **Start Stream** to capture the desktop at ~5 FPS (every 0.2s) and show a live preview in the app.

---

## Run from source (no build)

```cmd
cd controller
python app.py
```
Run as Administrator.

---

## Agent MVP

Minimal typed perception-planning-execution loop is available for experimentation.

In the GUI, use the **Agent MVP** panel:
- **Sense**: capture current observation only.
- **Plan**: build actions from the goal without executing.
- **Run Step**: run `sense -> plan -> execute -> verify` and show structured results.
- **Steps**: run the same goal repeatedly (1-20) for quick stability checks.
- **Cooldown**: shown in the panel as ms/action (based on `AGENT_MAX_ACTIONS_PER_SECOND`).
- Planners:
  - `rule`: deterministic local rules.
  - `gemini`: calls Gemini API and validates strict JSON actions.
  - `llm-stub`: intentionally non-executable placeholder.

Rule planner now supports:
- `move X Y`
- `double click`
- `move X Y then double click`
- `open folder "path"`
- `move X Y then open folder "path"`
- keyboard actions via Gemini plans: `type` and `hotkey` (macOS/Windows backends)

### Gemini planner setup

You can configure env vars in either:
- repo root: `.env`
- controller folder: `controller/.env`

Start by copying `.env.example` to `.env`, then fill values.

You can still set an API key directly in your shell before running app/CLI:

```bash
export GEMINI_API_KEY="your-key"
```

Optional tuning env vars:
- `AGENT_GEMINI_MODEL` (default: `gemini-3-flash-preview`)
- `AGENT_GEMINI_TIMEOUT_SECONDS` (default: `15`)
- `AGENT_GEMINI_MAX_OUTPUT_TOKENS` (default: `2048`, increase if logs show `MAX_TOKENS`)
- `AGENT_GEMINI_MAX_ACTIONS` (default: `8`)
- `AGENT_GEMINI_MAX_ABS_MOVE` (default: `200`)
- `AGENT_GEMINI_MAX_WAIT_MS` (default: `2000`)
- `AGENT_GEMINI_SUPPORTED_ACTIONS` (default: `move,wait,click,open_folder,hotkey,type`)
- `AGENT_GEMINI_FALLBACK_TO_RULE` (default: `false`)
- `AGENT_MAX_ACTIONS_PER_SECOND` (default: `20`)

Suggested relaxed local profile for fewer timeout/strictness issues:
- `AGENT_GEMINI_TIMEOUT_SECONDS=30` (or `45` on unstable connections)
- `AGENT_GEMINI_MAX_ACTIONS=12`
- `AGENT_GEMINI_MAX_ABS_MOVE=350`
- `AGENT_GEMINI_MAX_WAIT_MS=5000`
- `AGENT_GEMINI_FALLBACK_TO_RULE=true`
- `AGENT_MAX_ACTIONS_PER_SECOND=10`

Run one step:

```bash
cd controller
python agent_cli.py --planner rule --goal "move 80 0 then open folder \"~/Desktop\""
```

Logs are written to `controller/logs/agent_events.jsonl` by default.

Design doc: `AGENT_MVP_PLAN.md`.

---

## Notes

- **MouHID only**: Requires a USB mouse (MouHID). PS/2 (i8042prt) can be added later.
- **Admin required**: Driver load and controller both need elevated privileges.
- **Adapter architecture**: controller auto-selects backend by platform (`Windows` driver backend, `macOS` Quartz backend).
- **macOS permission**: grant Accessibility permission for the app/terminal before movement works.
- **Vision stream dependencies**: `mss` + `Pillow` are required for live screenshot preview.
