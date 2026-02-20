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

---

## Run from source (no build)

```cmd
cd controller
python app.py
```
Run as Administrator.

---

## Notes

- **MouHID only**: Requires a USB mouse (MouHID). PS/2 (i8042prt) can be added later.
- **Admin required**: Driver load and controller both need elevated privileges.
- **Adapter architecture**: controller auto-selects backend by platform (`Windows` driver backend, `macOS` Quartz backend).
- **macOS permission**: grant Accessibility permission for the app/terminal before movement works.
