"""
Backend selection based on host platform.
"""

from __future__ import annotations

import platform

try:
    from backends.base import InputBackend
    from backends.macos_backend import MacOSBackend
    from backends.unsupported_backend import UnsupportedBackend
    from backends.windows_backend import WindowsInputBackend
except ModuleNotFoundError:
    from controller.backends.base import InputBackend
    from controller.backends.macos_backend import MacOSBackend
    from controller.backends.unsupported_backend import UnsupportedBackend
    from controller.backends.windows_backend import WindowsInputBackend


def create_backend() -> InputBackend:
    system = platform.system()
    if system == "Windows":
        return WindowsInputBackend()
    if system == "Darwin":
        return MacOSBackend()
    return UnsupportedBackend(system)
