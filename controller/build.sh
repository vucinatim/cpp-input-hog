#!/usr/bin/env bash
# Build InputHog controller for macOS.
# Requires a Python with tkinter (e.g. python.org installer or system Python).

set -e
cd "$(dirname "$0")"

# Prefer Python with tkinter. On macOS 26+, system Tcl/Tk may have version quirks;
# python.org installers include bundled Tcl/Tk and often work better.
PYTHON=""
for p in /Library/Frameworks/Python.framework/Versions/*/bin/python3 /usr/local/bin/python3 /opt/homebrew/bin/python3 /usr/bin/python3; do
  [[ -x "$p" ]] || continue
  if "$p" -c "import tkinter" 2>/dev/null; then
    PYTHON="$p"
    break
  fi
done

if [[ -z "$PYTHON" ]]; then
  echo "No Python with tkinter found. Install Python from python.org (includes Tcl/Tk) or:"
  echo "  brew install python-tk@3.14  # if available for your Python"
  exit 1
fi

echo "Using: $PYTHON"
"$PYTHON" build.py --mode "${1:-release}" --install-deps
