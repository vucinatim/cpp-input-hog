"""
Compatibility shim.

The Windows client moved to controller/backends/windows_backend.py as part of
multi-adapter refactor. This module keeps old imports working.
"""

try:
    from backends.windows_backend import ERROR_CODES, WindowsInputBackend
except ModuleNotFoundError:
    from controller.backends.windows_backend import ERROR_CODES, WindowsInputBackend

InputHogClient = WindowsInputBackend

__all__ = ["InputHogClient", "ERROR_CODES"]
