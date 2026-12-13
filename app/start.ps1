<#
Starts the Mindscape app: the model server (server/app.py) on this computer's NVIDIA GPU, which also serves the site,
then opens it at http://localhost:8000/. Double-click "Mindscape - Start.bat", or

  powershell -ExecutionPolicy Bypass -File app\start.ps1 [-Models "vae,musicgen"] [-Port 8000] [-NoBrowser]

It uses what app\install.ps1 put in %LOCALAPPDATA%\Mindscape. Each path can be overridden with an environment
variable, for a machine set up by hand: ACESTEP_ROOT, ORCHESTRA_PYTHON, ORCHESTRA_HOME, FLUIDSYNTH_BIN, HF_HOME,
MINDSCAPE_BIGVGAN (the VAE's vocoder; Griffin-Lim without it).
The server listens on 127.0.0.1 only: no other computer can reach it. Stop it with Ctrl+C or by closing the window.
#>
param(
  [string]$Dir = $(if ($env:MINDSCAPE_HOME) { $env:MINDSCAPE_HOME } else { Join-Path $env:LOCALAPPDATA 'Mindscape' }),
  [int]$Port = 8000,
  [string]$Models = '',
  [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$url = "http://localhost:$Port/"

# Already running? Then just open it.
$h = $null
try { $h = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2 } catch { }
if ($h) {
  if ($h.app -eq 'mindscape') {
    Write-Host "The Mindscape app is already running: $url"
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
  }
  throw "Port $Port is used by another program. Close it, or start with -Port 8001 and open http://localhost:8001/."
}

# Output of a one-line Python command, ignoring its warnings (stderr would stop Windows PowerShell 5.1 here).
function Get-PyOutput($code) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { (& $py -c $code 2>$null) | Select-Object -Last 1 } finally { $ErrorActionPreference = $old }
}

$ace = if ($env:ACESTEP_ROOT) { $env:ACESTEP_ROOT } else { Join-Path $Dir 'ACE-Step-1.5' }
$py = Join-Path $ace '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "The models are not installed yet: run ""Mindscape - Install.bat"" first (no Python at $py)." }

$env:ACESTEP_ROOT = $ace
if (-not $env:ORCHESTRA_PYTHON) { $env:ORCHESTRA_PYTHON = Join-Path $Dir 'orchestra-env\Scripts\python.exe' }
if (-not $env:ORCHESTRA_HOME) { $env:ORCHESTRA_HOME = Join-Path $Dir 'orchestra' }
if (-not $env:HF_HOME) { $env:HF_HOME = Join-Path $Dir 'hf' } # model downloads stay outside the repository
if (-not $env:MINDSCAPE_BIGVGAN -and (Test-Path (Join-Path $Dir 'bigvgan\bigvgan_generator.pt'))) {
  $env:MINDSCAPE_BIGVGAN = Join-Path $Dir 'bigvgan'
}
$fsBin = $env:FLUIDSYNTH_BIN
if (-not $fsBin) {
  $exe = Get-ChildItem (Join-Path $Dir 'fluidsynth') -Recurse -Filter fluidsynth.exe -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($exe) { $fsBin = $exe.DirectoryName }
}
if ($fsBin) { $env:Path = "$fsBin;$env:Path" }
if ($Models) { $env:MINDSCAPE_MODELS = $Models }
if (-not $env:FFMPEG) {
  $ff = Get-PyOutput 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'
  if ($ff) { $env:FFMPEG = $ff }
}

$gb = Get-PyOutput 'import torch; print(round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1) if torch.cuda.is_available() else 0)'
$gpu = Get-PyOutput "import torch; print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none (CPU only)')"
Write-Host "GPU: $gpu ($gb GB)"
# Below ~14 GB the models don't fit together: keep only the one in use on the GPU.
if (-not $env:MINDSCAPE_PRESETS -and [double]$gb -gt 0 -and [double]$gb -lt 14) {
  $env:MINDSCAPE_PRESETS = Join-Path $repo 'server\presets.lowvram.yaml'
  Write-Host 'Small GPU: one model at a time on the GPU (server\presets.lowvram.yaml).'
}

if (-not $NoBrowser) {
  # Open the app as soon as the server answers (the models keep loading; the page shows their progress).
  Start-Job -ScriptBlock {
    param($u)
    for ($i = 0; $i -lt 180; $i++) {
      try { Invoke-RestMethod ($u + 'health') -TimeoutSec 2 | Out-Null; Start-Process $u; return } catch { Start-Sleep 1 }
    }
  } -ArgumentList $url | Out-Null
}

Write-Host "Mindscape app: $url (models load in the background; Ctrl+C to stop)" -ForegroundColor Green
Push-Location $repo
try {
  & $py -m uvicorn server.app:app --host 127.0.0.1 --port $Port
} finally {
  Pop-Location
}
