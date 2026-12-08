# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for InputHog Control
# For debugging: set console=True below and rebuild, or use InputHogControl-Debug.spec

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'backend_factory',
        'movements',
        'backends.base',
        'backends.windows_backend',
        'backends.macos_backend',
        'backends.unsupported_backend',
        'agent.loop',
        'agent.sensors',
        'agent.rule_planner',
        'agent.llm_planner_stub',
        'agent.gemini_planner',
        'agent.gemini_client',
        'agent.plan_parser',
        'agent.config',
        'agent.env_loader',
        'mss',
        'PIL',
        'PIL.Image',
        'PIL.ImageTk',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='InputHogControl',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
