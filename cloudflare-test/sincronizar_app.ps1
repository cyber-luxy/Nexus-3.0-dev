# Copia o app Flask da raiz para cloudflare-test\src (rode antes de cada dev/deploy).
$ErrorActionPreference = "Stop"
$cf   = $PSScriptRoot
$raiz = Split-Path $cf -Parent
$src  = Join-Path $cf "src"
$utf8 = New-Object System.Text.UTF8Encoding $false
$reservados = @("worker.py","passwords.py","ratelimit.py","flask_entry.py","compat_workers.py",
                "neon_http.py","psycopg_pool.py","groq.py","requests.py","_syncfetch.py",
                "r2_media.py","_templates_bundle.py")

# 1) modulos locais alcancaveis a partir do app.py e do core\ (segue imports, inclusive os lazy)
$padrao = '^\s*(?:from|import)\s+([A-Za-z_]\w*)'
$fila = New-Object System.Collections.Queue
$fila.Enqueue("app")
if (Test-Path (Join-Path $raiz "core")) {
  Get-ChildItem (Join-Path $raiz "core") -Recurse -Filter *.py | Select-String -Pattern $padrao |
    ForEach-Object { $fila.Enqueue($_.Matches[0].Groups[1].Value) }
}
$vistos = @{}
$copiados = @()
while ($fila.Count -gt 0) {
  $m = $fila.Dequeue()
  if ($vistos.ContainsKey($m)) { continue }
  $vistos[$m] = $true
  $arq = Join-Path $raiz "$m.py"
  if (-not (Test-Path $arq)) { continue }
  if ($reservados -contains "$m.py") { continue }
  Copy-Item $arq $src -Force
  $copiados += "$m.py"
  Select-String -Path $arq -Pattern $padrao | ForEach-Object { $fila.Enqueue($_.Matches[0].Groups[1].Value) }
}

# 2) core\
if (Test-Path (Join-Path $raiz "core")) {
  robocopy (Join-Path $raiz "core") (Join-Path $src "core") /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
}

# 3) templates -> modulo Python (DictLoader)
$tpl = Join-Path $raiz "templates"
$linhas = @("# gerado por sincronizar_app.ps1 - nao editar", "TEMPLATES = {")
if (Test-Path $tpl) {
  Get-ChildItem $tpl -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($tpl.Length + 1).Replace("\", "/")
    $txt = [System.IO.File]::ReadAllText($_.FullName, [System.Text.Encoding]::UTF8)
    $linhas += "    " + (ConvertTo-Json $rel -Compress) + ": " + (ConvertTo-Json $txt -Compress) + ","
  }
}
$linhas += "}"
[System.IO.File]::WriteAllText((Join-Path $src "_templates_bundle.py"), ($linhas -join "`n"), $utf8)

# 4) static -> Workers Assets (public\static)
$stat = Join-Path $raiz "static"
if (Test-Path $stat) {
  robocopy $stat (Join-Path $cf "public\static") /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
}

# 5) limpa restos da versao anterior e ignora tudo que e gerado
Remove-Item (Join-Path $src "templates"), (Join-Path $src "static") -Recurse -Force -ErrorAction SilentlyContinue
$ign = @("/core/", "/_templates_bundle.py", "__pycache__/") + ($copiados | ForEach-Object { "/$_" })
[System.IO.File]::WriteAllText((Join-Path $src ".gitignore"), (($ign -join "`n") + "`n"), $utf8)
New-Item -ItemType Directory -Path (Join-Path $cf "public") -Force | Out-Null
[System.IO.File]::WriteAllText((Join-Path $cf "public\.gitignore"), "static/`n", $utf8)

"py copiados: " + ($copiados -join ", ")
"templates embutidos: " + (($linhas.Count) - 3)
# limpeza: nada de backup nem .gitignore nos assets publicos
Get-ChildItem (Join-Path $cf "public") -Recurse -Force -File |
  Where-Object { $_.Name -match '\.(backup|bak)' -or $_.Name -eq '.gitignore' } |
  Remove-Item -Force
