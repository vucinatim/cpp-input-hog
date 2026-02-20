# Multi-Adapter Refactor Plan

## Goal

Support multiple platform adapters (Windows now, macOS next) while keeping one controller UI and one build workflow.

## Current Baseline

- Shared UI and movement logic:
  - `controller/app.py`
  - `controller/movements.py`
- Platform adapters:
  - `controller/backends/windows_backend.py` (implemented)
  - `controller/backends/macos_backend.py` (implemented, user-space Quartz)
  - `controller/backends/macos_stub_backend.py` (legacy scaffold)
  - `controller/backends/unsupported_backend.py` (fallback)
- Backend selection:
  - `controller/backend_factory.py`
- Build CLI:
  - `controller/build.py`

## Architecture Target

- `app.py` depends only on `InputBackend` interface (`controller/backends/base.py`).
- Platform-specific logic is isolated in adapter files.
- Factory chooses backend from `platform.system()`.
- Status model stays dict-based for fast evolution across adapters.

## Implementation Phases

### Phase 1: Interface Stabilization (completed)

- Keep required backend methods minimal:
  - `open`, `close`, `is_open`
  - `move_mouse`
  - `get_last_error`, `format_error`
  - `get_status`, `get_help_lines`
- Remove direct UI dependence on backend internals (e.g. `_handle`).

### Phase 2: Windows Adapter Hardening

- Keep IOCTL contract in:
  - `shared/ioctl.h`
  - `driver/driver.c`
  - `controller/backends/windows_backend.py`
- Add regression checks:
  - status query works after reconnect
  - request counters increment
  - errors surface as readable messages

### Phase 3: macOS Real Adapter (completed)

- Implemented:
  - user-space relative mouse injection via Quartz CGEvent APIs
  - status fields for availability/open/trust
  - actionable error text for Accessibility permission failures
  - factory mapping `Darwin -> MacOSBackend`

### Phase 4: Build and Packaging

- Keep one entry build command:
  - `python controller/build.py --mode release`
- Optional wrappers:
  - `controller/build.bat`
  - `controller/build-debug.bat`
- Add macOS helper script later:
  - `controller/build.sh`
- Per-platform artifacts:
  - Windows: `.exe`
  - macOS: binary now, `.app` packaging next

### Phase 5: CI Matrix (completed baseline)

- Implemented controller build matrix:
  - Windows (`InputHogControl-Windows`)
  - macOS (`InputHogControl-macOS`)
- Uses `controller/build.py` in workflow for consistent local/CI behavior.

### Phase 6: Testing Matrix

- Backend-level tests:
  - factory returns expected adapter by platform
  - mac backend reports trust/availability states clearly
- UI smoke tests:
  - connected/disconnected state transitions
  - status panel renders backend-specific fields
- End-to-end tests:
  - Windows driver path: real movement in Paint
  - macOS path: permission + movement once adapter is implemented

## Risks and Mitigations

- Import path differences (script mode vs package mode):
  - handled with fallback imports.
- Adapter status schema divergence:
  - UI renders known Windows keys and generic key/value fallback.
- PyInstaller missing dynamic modules:
  - explicit hidden imports in both spec files.

## Next Buildable Milestone

Add optional `.app` packaging + notarization path for macOS release builds.
