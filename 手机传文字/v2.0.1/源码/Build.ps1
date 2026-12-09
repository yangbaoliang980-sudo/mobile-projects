param([string]$QrPackage, [string]$OutputPath)

$ErrorActionPreference = 'Stop'
$sourceFolder = Join-Path $PSScriptRoot 'src'
$output = if ($OutputPath) { $OutputPath } else { Join-Path $PSScriptRoot ((Split-Path -Leaf $PSScriptRoot) + '.exe') }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler)) {
    throw 'The Windows .NET Framework 4.x compiler could not be found.'
}

$scratch = Join-Path ([IO.Path]::GetTempPath()) ('PhoneText.Build.' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($scratch)
$qrLibrary = Join-Path $scratch 'QRCoder.dll'
$qrLicense = Join-Path $scratch 'QRCoder-LICENSE.txt'
$download = Join-Path $scratch 'qrcoder.1.9.0.nupkg'
$built = Join-Path $scratch 'PhoneText.exe'
try {
    if (-not $QrPackage) {
        Invoke-WebRequest -UseBasicParsing -Uri 'https://api.nuget.org/v3-flatcontainer/qrcoder/1.9.0/qrcoder.1.9.0.nupkg' -OutFile $download
        $QrPackage = $download
    }
    $expected = '555F647CF2CC5EE79D1AE9823EA559CB51E7AF6B8F2AA5FAF66CB15F55FD59E4'
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $QrPackage).Hash -ne $expected) {
        throw 'The QRCoder package does not match the pinned SHA-256 digest.'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($QrPackage)
    try {
        [IO.Compression.ZipFileExtensions]::ExtractToFile($archive.GetEntry('lib/net40/QRCoder.dll'), $qrLibrary)
        [IO.Compression.ZipFileExtensions]::ExtractToFile($archive.GetEntry('LICENSE.txt'), $qrLicense)
    } finally {
        $archive.Dispose()
    }

    $sources = @(Get-ChildItem -LiteralPath $sourceFolder -Filter '*.cs' -File | ForEach-Object FullName)
    $arguments = @(
        '/nologo', '/target:winexe', '/optimize+', '/codepage:65001', '/platform:anycpu', '/warnaserror+',
        '/reference:System.dll', '/reference:System.Core.dll', '/reference:System.Drawing.dll', '/reference:System.Windows.Forms.dll',
        "/reference:$qrLibrary", "/resource:$qrLibrary,PhoneText.QRCoder.dll", "/resource:$qrLicense,PhoneText.QRCoder.LICENSE.txt",
        ('/win32manifest:' + (Join-Path $sourceFolder 'app.manifest')),
        ('/win32icon:' + (Join-Path $sourceFolder 'app.ico')),
        "/out:$built"
    )
    & $compiler @arguments @sources
    if ($LASTEXITCODE -ne 0) { throw "Build failed (exit $LASTEXITCODE)." }
    Copy-Item -LiteralPath $built -Destination $output -Force
    Write-Output $output
} finally {
    foreach ($file in @($qrLibrary, $qrLicense, $download, $built)) {
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file -Force }
    }
    Remove-Item -LiteralPath $scratch
}
