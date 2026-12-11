<#
.SYNOPSIS
  Renovación local de la parte Zapping de la EPG (TVN3), desde Chile.

.DESCRIPTION
  La guía completa de Zapping (guia.zappingtv.com) responde 502 fuera de Chile,
  así que GitHub Actions solo obtiene el `nowplaying` (~3 h) y TVN3 queda corto.
  Esta tarea local replica los pasos del job `update` del workflow de EPG solo
  para la parte zapping-guia-publica y publica el resultado en el release
  `datos`, igual que publish_epg.py en Actions. Los demás canales conservan
  sus fragmentos del estado publicado (datos_release pull) sin cambios.

  Pensada para la tarea programada «Lista M3U - EPG Zapping local» cada 6 h.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDirectory = Join-Path $projectRoot '.local-run'
$logPath = Join-Path $logDirectory 'epg-local.log'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null

function Log([string]$Message) {
  $line = "[$(Get-Date -Format o)] $Message"
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
  Write-Output $line
}

function Invoke-Step([string]$Description, [scriptblock]$Action) {
  Log "Inicio: $Description"
  # Sin consola (tarea programada), la salida de los hijos va al log: un pipe
  # muerto al imprimir aborta el proceso. Se captura con Continue temporal
  # porque git/python escriben progreso por stderr sin que sea error.
  $previousPreference = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  $output = @(& $Action 2>&1)
  $exitCode = $LASTEXITCODE
  $ErrorActionPreference = $previousPreference
  foreach ($entry in $output) {
    Add-Content -LiteralPath $logPath -Value ([string]$entry) -Encoding UTF8
  }
  if ($exitCode -ne 0) { throw "$Description falló con código $exitCode" }
  Log "OK: $Description"
}

$python = (Get-Command python -ErrorAction Stop).Source
$partsDir = Join-Path $env:TEMP ("epg-parts-local-" + [guid]::NewGuid().ToString('N'))

Push-Location $projectRoot
try {
  $dirty = (& git status --porcelain --untracked-files=no) -join "`n"
  if ($dirty) { throw "Hay cambios tracked sin commitear; no se sobrescriben: $dirty" }

  Invoke-Step 'git pull' { git pull --ff-only origin main }
  Invoke-Step 'datos_release pull' { & $python datos_release.py pull }
  New-Item -ItemType Directory -Path $partsDir -Force | Out-Null
  Invoke-Step 'fetch zapping-guia-publica' {
    & $python update_m3u.py --fetch-epg-part zapping-guia-publica --epg-parts-dir $partsDir
  }
  Invoke-Step 'build-epg-fragments' {
    & $python update_m3u.py --build-epg-fragments --epg-parts-dir $partsDir
  }
  Invoke-Step 'assemble-epg' { & $python update_m3u.py --assemble-epg }
  Invoke-Step 'publish_epg (release datos)' { & $python publish_epg.py }
  Log 'EPG Zapping local publicada.'
} catch {
  Log "ERROR: $($_.Exception.Message)"
  throw
} finally {
  Remove-Item $partsDir -Recurse -Force -ErrorAction SilentlyContinue
  Pop-Location
}
