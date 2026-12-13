<#
Builds the Mindscape app's release zip for Windows: what someone needs to install and start the app, and nothing
else (no tests, notebooks, training code or docs). Upload the files it writes to a GitHub release by hand.

  powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 [-Version 1.0.0]

Writes, into release\ (git-ignored):
  Mindscape-app-windows.zip   one folder, Mindscape\, with "Mindscape - Install.bat", "Mindscape - Start.bat",
                              START HERE.txt, app\, server\, site\ (with both checkpoints), model\vae\,
                              model\third_party\ (BigVGAN's code) and the orchestra package
  SHA256SUMS.txt              the zip's checksum
  RELEASE_NOTES.md            text for the release page

It packs the files as they are in this working copy (tracked files, plus new ones that are not git-ignored), so
uncommitted changes are included: build from a clean checkout of the commit you release.
#>
param([string]$Version = '1.0.0')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$out = Join-Path $repo 'release'
$zipPath = Join-Path $out 'Mindscape-app-windows.zip'

# What the app runs: the launchers, the installer, the server, the site it serves, the VAE's code and the GPT's package.
$include = @(
  '^Mindscape - (Install|Start)\.bat$',
  '^README\.md$',
  '^app/',
  '^server/',
  '^site/',
  '^model/vae/',
  '^model/third_party/',
  '^orchestra/(pyproject\.toml|README\.md|LIMITATIONS\.md)$',
  '^orchestra/orchestra/'
)
$exclude = @('/__pycache__/', '\.pyc$', '/tests?/', '\.ipynb$', '^server/colab/')

Push-Location $repo
try {
  $files = git -c core.quotepath=off ls-files -co --exclude-standard
  if ($LASTEXITCODE -ne 0) { throw 'git ls-files failed' }
} finally { Pop-Location }

$picked = $files | Where-Object {
  $f = $_
  ($include | Where-Object { $f -match $_ }) -and -not ($exclude | Where-Object { $f -match $_ }) -and
    (Test-Path -LiteralPath (Join-Path $repo $f) -PathType Leaf)
} | Sort-Object -Unique
foreach ($need in 'Mindscape - Install.bat', 'Mindscape - Start.bat', 'app/install.ps1', 'app/start.ps1',
                  'server/app.py', 'site/index.html', 'site/models/vae/best.pt', 'site/models/orchestra/model.pt',
                  'model/vae/transfer.py', 'orchestra/pyproject.toml') {
  if ($picked -notcontains $need) { throw "missing from the release: $need" }
}

$startHere = @"
Mindscape ${Version}: the app (Windows 10/11, NVIDIA GPU)

Changes the genre of a piece of music (classical, jazz, metal, pop) while keeping its tune, with
four models on your own GPU: our VAE, ACE-Step 1.5, MusicGen-Melody and our Orchestra GPT.
Without installing anything, the website runs the VAE in your browser:
https://dvelascoherruzo.github.io/Mindscape-genre-transfer/

1. Unzip this folder somewhere with about 30 GB free on the drive of your user profile
   (the models go into %LOCALAPPDATA%\Mindscape, not into this folder).
2. Double-click "Mindscape - Install.bat" once. It needs an internet connection and takes a while
   (ACE-Step 1.5, MusicGen-Melody, BigVGAN, FluidSynth). Running it again is safe.
3. Double-click "Mindscape - Start.bat". The app opens at http://localhost:8000/
   Close its window to stop it.

If Windows says it protected your PC: "More info" -> "Run anyway" (the files came from a download).
The app only listens to this computer (127.0.0.1); your clips are never uploaded.
More detail: app\README.md.
"@

if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($zipPath, 'Create')
try {
  function Add-Entry($name, [byte[]]$bytes) {
    $level = if ($name -match '\.(mp3|png|onnx|pt)$') { 'NoCompression' } else { 'Optimal' }
    $e = $zip.CreateEntry("Mindscape/$name", [System.IO.Compression.CompressionLevel]::$level)
    $s = $e.Open(); try { $s.Write($bytes, 0, $bytes.Length) } finally { $s.Dispose() }
  }
  $crlf = { param([string]$t) ($t -replace "`r`n", "`n") -replace "`n", "`r`n" }
  foreach ($f in $picked) {
    $path = Join-Path $repo $f
    if ($f -match '\.(bat|cmd|ps1)$') {
      # Windows scripts get CRLF line endings, whatever the checkout used.
      Add-Entry $f ([System.Text.Encoding]::UTF8.GetBytes((& $crlf ([IO.File]::ReadAllText($path)))))
    } else {
      Add-Entry $f ([IO.File]::ReadAllBytes($path))
    }
  }
  Add-Entry 'START HERE.txt' ([System.Text.Encoding]::UTF8.GetBytes((& $crlf $startHere)))
} finally { $zip.Dispose() }

$hash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLower()
Set-Content -Encoding ascii (Join-Path $out 'SHA256SUMS.txt') "$hash  Mindscape-app-windows.zip"
$mb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)

$notes = @"
## Mindscape ${Version}: the app for Windows

Runs all four models on your own NVIDIA GPU, on any clip: our VAE (with the BigVGAN vocoder), ACE-Step 1.5,
MusicGen-Melody and our Orchestra GPT. The [website](https://dvelascoherruzo.github.io/Mindscape-genre-transfer/)
runs the VAE in the browser without installing anything.

**Install:** download ``Mindscape-app-windows.zip`` ($mb MB), unzip it, double-click ``Mindscape - Install.bat``
once (about 30 GB into ``%LOCALAPPDATA%\Mindscape``, internet needed), then ``Mindscape - Start.bat``. The app
opens at http://localhost:8000/ and only listens to your own computer.

**Needs:** Windows 10/11 and an NVIDIA GPU (tested on an RTX 3080, 10 GB).

**SHA-256** of the zip: ``$hash``

MusicGen's weights are CC BY-NC 4.0 (non-commercial); see the repository README for every licence.
"@
[IO.File]::WriteAllText((Join-Path $out 'RELEASE_NOTES.md'), $notes, (New-Object System.Text.UTF8Encoding $false))

Write-Host "release\Mindscape-app-windows.zip: $($picked.Count + 1) files, $mb MB" -ForegroundColor Green
Write-Host "sha256 $hash"
