Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
$env:UV_LINK_MODE = "copy"
Set-Location $PSScriptRoot
powershell -ExecutionPolicy Bypass -File .\sincronizar_app.ps1
$code = "import sys, importlib.metadata as m; ep=[e for e in m.entry_points(group='console_scripts') if e.name=='pywrangler'][0]; sys.argv=['pywrangler']+sys.argv[1:]; ep.load()()"
uv run python -c $code deploy
