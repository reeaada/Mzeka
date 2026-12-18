# PowerShell 7 x64. The optional staging folder must be new or empty.
param([string]$Stage = (Join-Path $env:TEMP ("MzekaBuild23-" + [Guid]::NewGuid().ToString('N').Substring(0,8))))
$ErrorActionPreference='Stop'
$Stage = [IO.Path]::GetFullPath($Stage)
[IO.Directory]::CreateDirectory($Stage) | Out-Null
if (Get-ChildItem -LiteralPath $Stage -Force | Select-Object -First 1) {throw 'Choose an empty staging folder.'}
$portable = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\..\..\Mzeka.exe')).FullName
if ((Get-FileHash -LiteralPath $portable).Hash -ne '432C414DF7B402633114608C3B98CD4EE6B2D95214287CCC2BD96C61843B353D') {
    throw 'Expected the original portable Mzeka Desktop v0.0.18.'
}
$assembly = [Reflection.Assembly]::LoadFile($portable)
$stream = $assembly.GetManifestResourceStream('Mzeka.Player.zip')
$file = [IO.File]::Open((Join-Path $Stage 'Player.zip'),[IO.FileMode]::CreateNew)
try { $stream.CopyTo($file) } finally { $file.Dispose(); $stream.Dispose() }
python -I -B (Join-Path $PSScriptRoot 'prepare.py') $Stage
if ($LASTEXITCODE) {throw 'Unable to prepare application files.'}
& (Join-Path $PSScriptRoot 'compile.ps1') -Stage $Stage
python -I -B (Join-Path $PSScriptRoot 'cabinet.py') $Stage
if ($LASTEXITCODE) {throw 'Cabinet creation failed.'}
python -I -B (Join-Path $PSScriptRoot 'package_msi.py') $Stage
if ($LASTEXITCODE) {throw 'MSI packaging failed.'}
python -B (Join-Path $PSScriptRoot 'verify_files.py') $Stage
if ($LASTEXITCODE) {throw 'MSI validation failed.'}
& (Join-Path $PSScriptRoot 'compile.ps1') -Stage $Stage -Setup
Get-FileHash -LiteralPath (Join-Path $Stage 'Mzeka-Setup.exe')
