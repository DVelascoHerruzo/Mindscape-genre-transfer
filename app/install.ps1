<#
Installs what the Mindscape app needs to run the real models on this computer's NVIDIA GPU (Windows 10/11).
Run it once: double-click "Mindscape - Install.bat" in the repository folder, or

  powershell -ExecutionPolicy Bypass -File app\install.ps1

Everything goes into %LOCALAPPDATA%\Mindscape (about 30 GB), never into this folder:
  ACE-Step-1.5\     ACE-Step 1.5 and its Python environment, which also runs the server (VAE, MusicGen, ACE-Step)
  orchestra-env\    the Orchestra GPT's environment (Demucs, Basic Pitch with onnxruntime, pretty_midi)
  orchestra\work\   the GPT's model.pt (copied from site\models\orchestra\) and, after the first job, its soundfont
  fluidsynth\       FluidSynth 2.6.4, the official Windows build (plays the orchestra)
  hf\               model downloads (MusicGen-Melody now; ACE-Step's checkpoints on the first start)
  bigvgan\          BigVGAN v2 (NVIDIA, MIT licence, 489 MB): the VAE's vocoder (Griffin-Lim without it)

It needs an internet connection and installs uv (https://docs.astral.sh/uv/) if it is missing. Running it again is
safe: finished steps are skipped. Then start the app with "Mindscape - Start.bat" (app\start.ps1).
#>
param(
  [string]$Dir = $(if ($env:MINDSCAPE_HOME) { $env:MINDSCAPE_HOME } else { Join-Path $env:LOCALAPPDATA 'Mindscape' }),
  [switch]$SkipMusicGenDownload,
  [switch]$SkipBigVGAN
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue' # Invoke-WebRequest is much faster without the progress bar
$repo = Split-Path -Parent $PSScriptRoot
$env:UV_SYSTEM_CERTS = '1' # trust the Windows certificate store (needed behind TLS-inspecting networks)

function Step($n, $text) { Write-Host ''; Write-Host "[$n/8] $text" -ForegroundColor Cyan }
function Run($exe) {
  & $exe @args
  if ($LASTEXITCODE -ne 0) { throw "$exe $($args -join ' ') failed (exit code $LASTEXITCODE)" }
}

Write-Host "Mindscape app: installing into $Dir" -ForegroundColor Green
New-Item -ItemType Directory -Force $Dir | Out-Null

Step 1 'Checking the GPU'
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
  & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
} else {
  Write-Warning 'No NVIDIA driver found (nvidia-smi). The app will still install, but ACE-Step and MusicGen are very slow without a GPU.'
}

Step 2 'uv (Python and package manager)'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  $env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
}
Run uv --version

Step 3 'ACE-Step 1.5 and the server environment (the largest step)'
$ace = Join-Path $Dir 'ACE-Step-1.5'
if (-not (Test-Path (Join-Path $ace 'pyproject.toml'))) {
  if (Get-Command git -ErrorAction SilentlyContinue) {
    Run git clone --depth 1 https://github.com/ACE-Music/ACE-Step-1.5 $ace
  } else {
    $zip = Join-Path $Dir 'ace-step.zip'
    Invoke-WebRequest https://github.com/ACE-Music/ACE-Step-1.5/archive/refs/heads/main.zip -OutFile $zip
    Expand-Archive $zip -DestinationPath $Dir -Force
    Move-Item (Join-Path $Dir 'ACE-Step-1.5-main') $ace
    Remove-Item $zip
  }
}
Push-Location $ace
try { Run uv sync } finally { Pop-Location }
$acePy = Join-Path $ace '.venv\Scripts\python.exe'
Run uv pip install --python $acePy -r (Join-Path $repo 'server\requirements.txt')

Step 4 'The Orchestra GPT environment'
$orchEnv = Join-Path $Dir 'orchestra-env'
$orchPy = Join-Path $orchEnv 'Scripts\python.exe'
if (-not (Test-Path $orchPy)) { Run uv venv --python 3.12 $orchEnv }
Run uv pip install --python $orchPy torch torchaudio --index-url https://download.pytorch.org/whl/cu128
Run uv pip install --python $orchPy numpy pretty_midi transformers huggingface_hub librosa soundfile demucs 'setuptools<81' `
  onnxruntime mir_eval 'resampy<0.4.3' scikit-learn scipy typing-extensions
# basic-pitch asks for TensorFlow < 2.15.1, which has no wheel for Python 3.12 on Windows; it runs its bundled
# ONNX model with onnxruntime instead, so it is installed without its dependencies.
Run uv pip install --python $orchPy --no-deps basic-pitch
Run uv pip install --python $orchPy --no-deps (Join-Path $repo 'orchestra')

Step 5 'The GPT model'
$work = Join-Path $Dir 'orchestra\work'
New-Item -ItemType Directory -Force $work | Out-Null
Copy-Item (Join-Path $repo 'site\models\orchestra\model.pt') (Join-Path $work 'model.pt') -Force

Step 6 'FluidSynth'
$fs = Join-Path $Dir 'fluidsynth'
if (-not (Get-ChildItem $fs -Recurse -Filter fluidsynth.exe -ErrorAction SilentlyContinue)) {
  $zip = Join-Path $Dir 'fluidsynth.zip'
  Invoke-WebRequest https://github.com/FluidSynth/fluidsynth/releases/download/v2.6.4/fluidsynth-v2.6.4-win10-x64-cpp11.zip -OutFile $zip
  Expand-Archive $zip -DestinationPath $fs -Force
  Remove-Item $zip
}

Step 7 'MusicGen-Melody (about 6 GB)'
$env:HF_HOME = Join-Path $Dir 'hf'
if ($SkipMusicGenDownload) {
  Write-Host 'Skipped: it downloads on the first start.'
} else {
  Run $acePy -c "import truststore; truststore.inject_into_ssl(); from huggingface_hub import snapshot_download; snapshot_download('facebook/musicgen-melody')"
}

Step 8 'BigVGAN vocoder for the VAE (489 MB)'
# The same pinned revision and checksums as model/vae/vocoder.py.
$bv = Join-Path $Dir 'bigvgan'
$bvUrl = 'https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x/resolve/95a9d1dcb12906c03edd938d77b9333d6ded7dfb'
$bvFiles = @{
  'config.json'          = '65b7f487bfaf15256056a75f6667ef5f640214c981922a111927873705ea4ddb'
  'bigvgan_generator.pt' = 'd9fe7ec6bd0b44ed9d66973d5012d8181c1570b01e5c72df51973e241dccd357'
}
if ($SkipBigVGAN) {
  Write-Host 'Skipped: the VAE uses Griffin-Lim.'
} else {
  New-Item -ItemType Directory -Force $bv | Out-Null
  foreach ($name in $bvFiles.Keys) {
    $file = Join-Path $bv $name
    if ((Test-Path $file) -and (Get-FileHash $file -Algorithm SHA256).Hash -eq $bvFiles[$name]) { continue }
    Invoke-WebRequest "$bvUrl/$name" -OutFile $file
    if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $bvFiles[$name]) {
      Remove-Item $file
      throw "$name does not match the BigVGAN file the app was tested with."
    }
  }
}

Write-Host ''
Write-Host 'Done. Start the app with "Mindscape - Start.bat".' -ForegroundColor Green
Write-Host 'The first start also downloads ACE-Step 1.5''s checkpoints, so it takes a few minutes longer.'
