# Sobe o Worker local com tudo que ele precisa
Set-Location $PSScriptRoot
$env:UV_LINK_MODE = "copy"
$url = (Get-Content .dev.vars | Where-Object { $_ -like "DATABASE_URL=*" }) -replace '^DATABASE_URL=', ''
$env:CLOUDFLARE_HYPERDRIVE_LOCAL_CONNECTION_STRING_HYPERDRIVE = $url
& "$PSScriptRoot\sincronizar_app.ps1"
uv run pywrangler dev