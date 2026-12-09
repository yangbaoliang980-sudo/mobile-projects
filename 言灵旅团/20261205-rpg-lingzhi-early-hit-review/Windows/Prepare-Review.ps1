param(
    [Parameter(Mandatory=$true)][string]$BaseZip,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$reviewManifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$releaseArchive = (Resolve-Path -LiteralPath $BaseZip).Path
if ((Get-FileHash -LiteralPath $releaseArchive -Algorithm SHA256).Hash -ne $reviewManifest.baseZipSha256) {
    throw 'The Windows baseline ZIP does not match 20261202-230324.'
}
$target = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if (Test-Path -LiteralPath $target) {
    throw 'Choose a new directory for the review build.'
}
[void][System.IO.Directory]::CreateDirectory($target)
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($releaseArchive, $target)
$portable = Join-Path $target 'YanlingBrigade-Windows'
$reviewPython = Join-Path $portable 'Runtime/Python/python.exe'
& $reviewPython -B -X utf8 (Join-Path $PSScriptRoot 'Review.py') prepare $portable
if ($LASTEXITCODE -ne 0) { throw 'Review preparation failed. See the error above.' }
