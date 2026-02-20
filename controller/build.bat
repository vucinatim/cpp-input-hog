@echo off
REM Build InputHogControl.exe with cross-platform build CLI

cd /d "%~dp0"

python build.py --mode release --install-deps

if %ERRORLEVEL% equ 0 (
    echo.
    echo Build complete. Output: dist\InputHogControl.exe
) else (
    echo Build failed.
    exit /b 1
)
