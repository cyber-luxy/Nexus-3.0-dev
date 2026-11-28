param(
    [string]$Base = "https://nexus-cloudflare-test.null-archives.workers.dev",
    [switch]$Deploy
)

Set-Location $PSScriptRoot

if ($Deploy) {
    $env:UV_LINK_MODE = "copy"
    Write-Host "== DEPLOY ==" -ForegroundColor Cyan
    uv run python -c "import sys, importlib.metadata as m; ep=[e for e in m.entry_points(group='console_scripts') if e.name=='pywrangler'][0]; sys.argv=['pywrangler']+sys.argv[1:]; ep.load()()" deploy
    if ($LASTEXITCODE -ne 0) { throw "Deploy falhou." }
}

function Teste($titulo, $caminho) {
    Write-Host "`n== $titulo ==" -ForegroundColor Cyan
    curl.exe -s -w "`n(http %{http_code}, tempo: %{time_total}s)`n" "$Base$caminho"
}

Teste "PBKDF2 WebCrypto 100000 (gera, verifica certa/errada)" "/hash?n=100000"
Teste "PBKDF2 confere com valor conhecido" "/hash-vector"
Teste "PBKDF2 acima do limite (deve falhar)" "/hash?n=600000"
Teste "Banco (1a chamada, fria)" "/db"
Teste "Banco (2a chamada)" "/db"

Write-Host "`n== Werkzeug aceita o hash gerado no Worker? ==" -ForegroundColor Cyan
$json = curl.exe -s "$Base/hash-compat" | ConvertFrom-Json
if ($json.hash) {
    python -c "import sys; from werkzeug.security import check_password_hash as c; print('verifica certa :', c(sys.argv[1], 'SenhaDeTeste123!')); print('verifica errada:', c(sys.argv[1], 'outra'))" $json.hash
} else {
    Write-Host "Worker nao devolveu hash." -ForegroundColor Red
}

Write-Host "`n== Rate limit (3 true, depois false) ==" -ForegroundColor Cyan
$chave = "t" + (Get-Random)
1..5 | ForEach-Object {
    curl.exe -s "$Base/ratelimit?key=$chave&limit=3&window=60"
    Write-Host ""
}

Write-Host "`n== STREAMING (5 partes, 1s entre elas) ==" -ForegroundColor Cyan
curl.exe -sN "$Base/stream?n=5&delay=1" | ForEach-Object {
    "{0:HH:mm:ss.fff}  {1}" -f (Get-Date), $_
}