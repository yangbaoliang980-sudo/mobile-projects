param(
    [Parameter(Mandatory = $true)][string]$JavaHome,
    [Parameter(Mandatory = $true)][string]$PlatformJar,
    [Parameter(Mandatory = $true)][string]$BuildTools,
    [Parameter(Mandatory = $true)][string]$ZxingJar
)

$ErrorActionPreference = 'Stop'
$project = Join-Path $PSScriptRoot 'android'
$javaBin = Join-Path $JavaHome 'bin'
$aapt = Join-Path $BuildTools 'aapt2.exe'
$align = Join-Path $BuildTools 'zipalign.exe'
$d8 = Join-Path $BuildTools 'lib/d8.jar'
$signer = Join-Path $BuildTools 'lib/apksigner.jar'
$output = Join-Path $PSScriptRoot 'PhoneText-Android.apk'
$scratchPrefix = Join-Path ([IO.Path]::GetTempPath()) 'PhoneText.AndroidBuild.'
$scratch = $scratchPrefix + [Guid]::NewGuid().ToString('N')
$source = Join-Path $scratch 'source'
$classes = Join-Path $scratch 'classes'
$dex = Join-Path $scratch 'dex'
$scratchRes = Join-Path $scratch 'resources.zip'
$classesJar = Join-Path $scratch 'classes.jar'
$baseApk = Join-Path $scratch 'unaligned.apk'
$aligned = Join-Path $scratch 'aligned.apk'
$signed = Join-Path $scratch 'signed.apk'

function Invoke-BuildTool([string]$File, [string[]]$Arguments) {
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($File)) failed (exit $LASTEXITCODE)." }
}

$javaExe = Join-Path $javaBin 'java.exe'
foreach ($dependency in @($javaExe, $PlatformJar, $aapt, $align, $d8, $signer, $ZxingJar)) {
    if (-not (Test-Path -LiteralPath $dependency -PathType Leaf)) { throw "Missing dependency $dependency" }
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $ZxingJar).Hash -ne '71DE5D89341B5FCF5DD89DA7F44E84D825D0E084CDF3EC77C9ABE26B0F0CEB13') {
    throw 'The ZXing Core 3.5.4 package does not match the pinned SHA-256 digest.'
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.Security
[void][IO.Directory]::CreateDirectory($classes)
[void][IO.Directory]::CreateDirectory($dex)

try {
    Copy-Item -LiteralPath $project -Destination $source -Recurse
    Invoke-BuildTool $aapt @('compile', '--dir', (Join-Path $source 'res'), '-o', $scratchRes)
    Invoke-BuildTool $aapt @('link', '-o', $baseApk, '-I', $PlatformJar, '--manifest', (Join-Path $source 'AndroidManifest.xml'),
        '--min-sdk-version', '23', '--target-sdk-version', '35', '-A', (Join-Path $source 'assets'), $scratchRes)

    $sources = @(Get-ChildItem -LiteralPath (Join-Path $source 'src') -Filter '*.java' -Recurse -File | ForEach-Object FullName)
    Invoke-BuildTool (Join-Path $javaBin 'javac.exe') (@('--release', '8', '-encoding', 'UTF-8', '-classpath', "$PlatformJar;$ZxingJar", '-d', $classes) + $sources)
    [IO.Compression.ZipFile]::CreateFromDirectory($classes, $classesJar)
    Invoke-BuildTool $javaExe @('-cp', $d8, 'com.android.tools.r8.D8', '--release', '--min-api', '23', '--lib', $PlatformJar, '--output', $dex, $classesJar, $ZxingJar)

    $archive = [IO.Compression.ZipFile]::Open($baseApk, [IO.Compression.ZipArchiveMode]::Update)
    try {
        foreach ($part in Get-ChildItem -LiteralPath $dex -Filter '*.dex' -File) {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $part.FullName, $part.Name, [IO.Compression.CompressionLevel]::Optimal)
        }
    } finally { $archive.Dispose() }
    Invoke-BuildTool $align @('-f', '4', $baseApk, $aligned)

    $keyDir = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'PhoneText/AndroidSigning'
    [void][IO.Directory]::CreateDirectory($keyDir)
    $key = Join-Path $keyDir 'phonetext.p12'
    $protectedSecret = Join-Path $keyDir 'password.dpapi'
    $scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
    if (Test-Path -LiteralPath $protectedSecret) {
        $secret = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($protectedSecret), $null, $scope)
    } else {
        if (Test-Path -LiteralPath $key) { throw 'The local APK signing key already exists, but its protected password is missing.' }
        $secret = [byte[]]::new(24)
        $random = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $random.GetBytes($secret) } finally { $random.Dispose() }
        [IO.File]::WriteAllBytes($protectedSecret, [Security.Cryptography.ProtectedData]::Protect($secret, $null, $scope))
    }

    $previousSecret = $env:PHONETEXT_ANDROID_SIGNING_SECRET
    $env:PHONETEXT_ANDROID_SIGNING_SECRET = [Convert]::ToBase64String($secret)
    try {
        if (-not (Test-Path -LiteralPath $key)) {
            Invoke-BuildTool (Join-Path $javaBin 'keytool.exe') @('-genkeypair', '-keystore', $key, '-storetype', 'PKCS12', '-alias', 'phonetext',
                '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10000', '-dname', 'CN=PhoneText Android',
                '-storepass:env', 'PHONETEXT_ANDROID_SIGNING_SECRET')
        }
        Invoke-BuildTool $javaExe @('-jar', $signer, 'sign', '--ks', $key, '--ks-key-alias', 'phonetext',
            '--ks-pass', 'env:PHONETEXT_ANDROID_SIGNING_SECRET', '--v4-signing-enabled', 'false', '--out', $signed, $aligned)
    } finally { $env:PHONETEXT_ANDROID_SIGNING_SECRET = $previousSecret }

    Invoke-BuildTool $align @('-c', '4', $signed)
    Invoke-BuildTool $javaExe @('-jar', $signer, 'verify', '--verbose', $signed)
    Copy-Item -LiteralPath $signed -Destination $output -Force
    Write-Output $output
} finally {
    $fullScratch = [IO.Path]::GetFullPath($scratch)
    if ($fullScratch.StartsWith([IO.Path]::GetFullPath($scratchPrefix), [StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $fullScratch -Recurse -Force
    }
}
