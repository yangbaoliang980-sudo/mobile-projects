[CmdletBinding()]
param(
    [string] $AndroidSdk = $env:ANDROID_HOME,
    [string] $JavaHome = $env:JAVA_HOME
)

$ErrorActionPreference = 'Stop'

function Invoke-BuildTool {
    param([string] $Executable, [string[]] $ToolArguments)
    & $Executable @ToolArguments
    if ($LASTEXITCODE -ne 0) {
        throw "$(Split-Path -Leaf $Executable) exited with code $LASTEXITCODE."
    }
}

if (-not $AndroidSdk) {
    $AndroidSdk = @(
        $env:ANDROID_SDK_ROOT
        (Join-Path $env:LOCALAPPDATA 'Android\Sdk')
        'D:\YanlingAndroid\tools\sdk'
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } |
        Select-Object -First 1
}
if (-not $AndroidSdk) {
    throw 'Set ANDROID_HOME or pass -AndroidSdk with an Android SDK containing platform 34+ and Build Tools 34+.'
}
if (-not $JavaHome) {
    $javacCommand = Get-Command javac.exe -ErrorAction SilentlyContinue
    if ($javacCommand) {
        $JavaHome = Split-Path -Parent (Split-Path -Parent $javacCommand.Source)
    } else {
        $JavaHome = 'D:\YanlingAndroid\tools\jdk'
    }
}

$platform = Get-ChildItem -LiteralPath (Join-Path $AndroidSdk 'platforms') -Directory |
    Where-Object { $_.Name -match '^android-(\d+)$' -and [int] $Matches[1] -ge 34 } |
    Sort-Object { [int] ($_.Name -replace 'android-', '') } -Descending |
    Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'android.jar') -PathType Leaf } |
    Select-Object -First 1
$tools = Get-ChildItem -LiteralPath (Join-Path $AndroidSdk 'build-tools') -Directory |
    Where-Object { $_.Name -match '^(\d+)\.\d+\.\d+$' -and [int] $Matches[1] -ge 34 } |
    Sort-Object { [version] $_.Name } -Descending |
    Select-Object -First 1
if (-not $platform -or -not $tools) {
    throw 'Install Android SDK Platform 34 or later and stable Android Build Tools 34.0.0 or later.'
}

$androidJar = Join-Path $platform.FullName 'android.jar'
$toolRoot = $tools.FullName
$java = Join-Path $JavaHome 'bin\java.exe'
$javac = Join-Path $JavaHome 'bin\javac.exe'
$jar = Join-Path $JavaHome 'bin\jar.exe'
$keytool = Join-Path $JavaHome 'bin\keytool.exe'
if (-not (Test-Path -LiteralPath $javac -PathType Leaf)) {
    throw 'Set JAVA_HOME or pass -JavaHome with a JDK 17 or later.'
}

$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).ProviderPath
$buildRoot = '.build'
$signingRoot = '.signing'
$stage = Join-Path $buildRoot ([guid]::NewGuid().ToString('N'))
$generatedSources = Join-Path $stage 'generated'
$classes = Join-Path $stage 'classes'
$dex = Join-Path $stage 'dex'
$resources = Join-Path $stage 'resources.zip'
$classJar = Join-Path $stage 'classes.jar'
$unsignedApk = Join-Path $stage 'unsigned.apk'
$alignedApk = Join-Path $stage 'aligned.apk'
$signedApk = Join-Path $stage 'signed.apk'
$keystore = Join-Path $signingRoot 'ankicollector.p12'
$passwordFile = Join-Path $signingRoot 'password.txt'
$output = 'AnkiCollector.apk'
$buildLock = $null

Push-Location -LiteralPath $projectRoot
try {
    $null = New-Item -ItemType Directory -Force -Path $buildRoot
    $lockPath = Join-Path $projectRoot (Join-Path $buildRoot 'build.lock')
    $buildLock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
    $null = New-Item -ItemType Directory -Force -Path $generatedSources, $classes, $dex, $signingRoot
    Invoke-BuildTool "$toolRoot\aapt2.exe" @(
        'compile', '--dir', 'app/res', '-o', $resources
    )
    Invoke-BuildTool "$toolRoot\aapt2.exe" @(
        'link', '-I', $androidJar, '--manifest', 'app/AndroidManifest.xml',
        '--java', $generatedSources, '-o', $unsignedApk, $resources
    )

    $sources = Get-ChildItem -LiteralPath 'app/src', $generatedSources -Recurse -File -Filter '*.java' |
        ForEach-Object { (Resolve-Path -LiteralPath $_.FullName -Relative) }
    Invoke-BuildTool $javac (@('-encoding', 'UTF-8', '--release', '8', '-classpath', $androidJar,
        '-d', $classes) + $sources)
    Invoke-BuildTool $jar @('--create', '--file', $classJar, '-C', $classes, '.')
    Invoke-BuildTool $java @(
        '-cp', "$toolRoot\lib\d8.jar", 'com.android.tools.r8.D8', '--release',
        '--min-api', '26', '--lib', $androidJar, '--output', $dex, $classJar
    )
    Invoke-BuildTool $jar @('--update', '--file', $unsignedApk, '-C', $dex, 'classes.dex')
    Invoke-BuildTool "$toolRoot\zipalign.exe" @('-f', '4', $unsignedApk, $alignedApk)

    if (-not (Test-Path -LiteralPath $keystore -PathType Leaf)) {
        if (-not (Test-Path -LiteralPath $passwordFile -PathType Leaf)) {
            [guid]::NewGuid().ToString('N') | Set-Content -LiteralPath $passwordFile -Encoding ascii
        }
        Invoke-BuildTool $keytool @(
            '-genkeypair', '-keystore', $keystore, '-storetype', 'PKCS12',
            '-storepass:file', $passwordFile, '-alias', 'ankicollector', '-keyalg', 'RSA',
            '-keysize', '3072', '-validity', '10000', '-dname', 'CN=Anki Collector'
        )
    }
    if (-not (Test-Path -LiteralPath $passwordFile -PathType Leaf)) {
        throw 'The existing signing key requires .signing/password.txt.'
    }
    Invoke-BuildTool $java @(
        '-jar', "$toolRoot\lib\apksigner.jar", 'sign', '--ks', $keystore,
        '--ks-key-alias', 'ankicollector', '--ks-pass', "file:$passwordFile",
        '--v4-signing-enabled', 'false', '--out', $signedApk, $alignedApk
    )
    Invoke-BuildTool $java @('-jar', "$toolRoot\lib\apksigner.jar", 'verify', '--verbose', $signedApk)
    Invoke-BuildTool "$toolRoot\zipalign.exe" @('-c', '4', $signedApk)
    Copy-Item -LiteralPath $signedApk -Destination $output -Force
    Get-Item -LiteralPath $output
} finally {
    try {
        if (Test-Path -LiteralPath $stage -PathType Container) {
            $resolvedStage = (Resolve-Path -LiteralPath $stage).ProviderPath
            $expectedParent = Join-Path $projectRoot $buildRoot
            if ([IO.Path]::GetDirectoryName($resolvedStage) -eq $expectedParent -and
                [IO.Path]::GetFileName($resolvedStage) -match '^[0-9a-f]{32}$') {
                Remove-Item -LiteralPath $resolvedStage -Recurse -Force
            }
        }
    } finally {
        if ($buildLock) {
            $buildLock.Dispose()
        }
        Pop-Location
    }
}
