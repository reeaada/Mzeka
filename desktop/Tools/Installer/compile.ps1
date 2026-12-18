# Compile against the on-device Windows .NET Framework, using PowerShell 7's Roslyn.
param([Parameter(Mandatory=$true)][string]$Stage, [switch]$Setup)
$ErrorActionPreference = 'Stop'
$Stage = [IO.Path]::GetFullPath($Stage)
foreach ($dll in 'Microsoft.CodeAnalysis.dll','Microsoft.CodeAnalysis.CSharp.dll') {
    [Reflection.Assembly]::LoadFrom((Join-Path $PSHOME $dll)) | Out-Null
}
$fx = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
[Microsoft.CodeAnalysis.MetadataReference[]]$refs = @('mscorlib.dll','System.dll','System.Core.dll',
    'System.Drawing.dll','System.Windows.Forms.dll') | ForEach-Object {
    [Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile((Join-Path $fx $_))
}
$name = if ($Setup) { 'Mzeka-Setup' } else { 'Mzeka' }
[Microsoft.CodeAnalysis.ResourceDescription[]]$resources = @()
if ($Setup) {
    $output = Join-Path $Stage 'Mzeka-Setup.exe'
    $payload = Join-Path $Stage 'Mzeka.msi'
    $banner = Join-Path $Stage 'player\app\assets\vinyl.jpg'
    $brand = Join-Path $Stage 'player\app\assets\logo.png'
    $code = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'Setup.cs')).Replace('MSI_SHA256',(Get-FileHash -LiteralPath $payload).Hash)
    foreach ($entry in @($payload,$banner,$brand)) {
        $open = [Func[System.IO.Stream]]({ [IO.File]::OpenRead($entry) }.GetNewClosure())
        $resources += [Microsoft.CodeAnalysis.ResourceDescription]::new([IO.Path]::GetFileName($entry),$open,$false)
    }
} else {
    $output = Join-Path $Stage 'player\Mzeka.exe'
    $code = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'Player.cs'))
}
[Microsoft.CodeAnalysis.SyntaxTree[]]$trees = @([Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText($code))
$options = [Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::WindowsApplication)
$options = $options.WithPlatform([Microsoft.CodeAnalysis.Platform]::X64).WithOptimizationLevel([Microsoft.CodeAnalysis.OptimizationLevel]::Release).WithDeterministic($true)
$compilation = [Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($name, $trees, $refs, $options)
$icon = [IO.File]::OpenRead((Join-Path $Stage 'Mzeka.ico'))
$win32 = $compilation.CreateDefaultWin32Resources($true, $false, $null, $icon)
$exe = [IO.File]::Open($output, [IO.FileMode]::CreateNew)
try {
    $result = $compilation.Emit($exe, $null, $null, $win32, $resources, $null, $null, $null, $null, $null, [Threading.CancellationToken]::None)
    if (!$result.Success) { throw ($result.Diagnostics -join [Environment]::NewLine) }
} finally {
    $exe.Dispose()
    $win32.Dispose()
    $icon.Dispose()
}
Get-Item -LiteralPath $output | Select-Object FullName,Length
