<#
Runs the Mindscape model server on this computer's NVIDIA GPU and opens the site connected to it.

  powershell -ExecutionPolicy Bypass -File server\start_local.ps1
  powershell -ExecutionPolicy Bypass -File server\start_local.ps1 -Models "musicgen,vae" -Site none

One-time setup (see server/README.md, "Run it on this computer"):
  git clone https://github.com/ACE-Music/ACE-Step-1.5 C:\musicst\ACE-Step-1.5
  cd C:\musicst\ACE-Step-1.5; uv sync
  uv pip install --python C:\musicst\ACE-Step-1.5\.venv\Scripts\python.exe -r <repo>\server\requirements.txt

The server listens on 127.0.0.1 only: other computers cannot reach it. The browser that opens the
site uses it through the ?server= link, which also switches ACE-Step and MusicGen to "GPU server".
Stop it with Ctrl+C.
#>
param(
  [string]$AceStepRoot = $(if ($env:ACESTEP_ROOT) { $env:ACESTEP_ROOT } else { 'C:\musicst\ACE-Step-1.5' }),
  [int]$Port = 8000,
  [string]$Models = 'vae,musicgen,ace-step-lora',
  [ValidateSet('live', 'none')][string]$Site = 'live'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $AceStepRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "No Python at $py. Clone ACE-Step 1.5 there and run 'uv sync' first (see the header of this script)." }

$env:ACESTEP_ROOT = $AceStepRoot
$env:MINDSCAPE_MODELS = $Models
if (-not $env:HF_HOME) { $env:HF_HOME = 'C:\musicst\hf' } # model downloads stay outside OneDrive
if (-not $env:FFMPEG) {
  $ff = & $py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())" 2>$null
  if ($ff) { $env:FFMPEG = $ff }
}

$gb = & $py -c "import torch; print(round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1) if torch.cuda.is_available() else 0)" 2>$null
$gpu = & $py -c "import torch; print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none (CPU only)')" 2>$null
Write-Host "GPU: $gpu ($gb GB)"
# Below ~14 GB the three models don't fit together: keep only the one in use on the GPU.
if (-not $env:MINDSCAPE_PRESETS -and [double]$gb -gt 0 -and [double]$gb -lt 14) {
  $env:MINDSCAPE_PRESETS = Join-Path $PSScriptRoot 'presets.lowvram.yaml'
  Write-Host "Using $($env:MINDSCAPE_PRESETS) (small GPU)"
}

if ($Site -eq 'live') {
  $link = 'https://dvelascoherruzo.github.io/Mindscape-genre-transfer/?server=' + [uri]::EscapeDataString("http://localhost:$Port")
  Write-Host "Opening $link"
  Write-Host 'If the browser asks to let the site access apps on this device, allow it (that is this server).'
  Start-Process $link
}

Push-Location $repo
try {
  & $py -m uvicorn server.app:app --host 127.0.0.1 --port $Port
} finally {
  Pop-Location
}
