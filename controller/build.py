"""
Cross-platform build CLI for InputHog controller app.
"""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str], cwd: Path) -> None:
    subprocess.run(cmd, cwd=str(cwd), check=True)


def _default_spec(mode: str) -> str:
    if mode == "debug":
        return "InputHogControl-Debug.spec"
    return "InputHogControl.spec"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build InputHog controller with PyInstaller.")
    parser.add_argument("--mode", choices=["release", "debug"], default="release")
    parser.add_argument("--python", help="Python executable path (must have tkinter). Default: sys.executable.")
    parser.add_argument("--spec", help="Explicit spec file path (relative to controller/).")
    parser.add_argument("--install-deps", action="store_true", help="Install requirements before build.")
    parser.add_argument("--no-clean", action="store_true", help="Skip --clean build.")
    args = parser.parse_args()

    controller_dir = Path(__file__).resolve().parent
    spec = args.spec or _default_spec(args.mode)
    python_exe = args.python or sys.executable

    if args.install_deps:
        _run([python_exe, "-m", "pip", "install", "-r", "requirements.txt"], controller_dir)

    pyinstaller_cmd = [python_exe, "-m", "PyInstaller"]
    if not args.no_clean:
        pyinstaller_cmd.append("--clean")
    pyinstaller_cmd.append(spec)
    _run(pyinstaller_cmd, controller_dir)

    dist_dir = controller_dir / "dist"
    app_name = "InputHogControl-Debug" if args.mode == "debug" else "InputHogControl"
    if platform.system() == "Windows":
        app_path = dist_dir / f"{app_name}.exe"
    else:
        app_path = dist_dir / app_name

    print()
    print(f"Build complete ({args.mode}).")
    print(f"Expected output: {app_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

