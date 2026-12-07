param([switch]$Resume)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$tools = Join-Path $root 'tools'
$editor = 'C:\Program Files\Unity\Hub\Editor\6000.6.6f1\Editor'
$python = 'D:\wb\WorkBuddy\resources\vendor\python\python.exe'
$env:JAVA_HOME = Join-Path $tools 'jdk'
$env:ANDROID_HOME = Join-Path $tools 'sdk'
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:GRADLE_USER_HOME = Join-Path $root 'gradle-cache'
$env:YL_ANDROID_EXPORT = Join-Path $root 'export'
$env:YL_ANDROID_PACKAGE = 'com.yanlingbrigade.gamecandidate'
$env:PYTHONUTF8 = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'

$markers = @(
    "$env:ANDROID_HOME\cmdline-tools\latest\bin\sdkmanager.bat",
    "$tools\android-ndk-r27c\toolchains\llvm\prebuilt\windows-x86_64\bin\clang++.exe"
)
$deadline = [DateTime]::UtcNow.AddMinutes(10)
while ($markers.Where({ -not (Test-Path -LiteralPath $_) }).Count -gt 0) {
    if ([DateTime]::UtcNow -ge $deadline) { throw 'Pinned SDK or NDK restoration did not finish' }
    Start-Sleep -Seconds 6
}
$sdkSource = "$env:ANDROID_HOME\cmdline-tools\latest\source.properties"
if (-not (Test-Path -LiteralPath $sdkSource)) { throw 'Android command-line tools are incomplete' }
if (-not $Resume) {
$editorArgs = @(
    '-batchmode', '-nographics', '-quit', '-job-worker-count', '2',
    '-projectPath', "$root\UnityProject", '-buildTarget', 'Android',
    '-executeMethod', 'BrigadeAndroidBuild.Export', '-logFile', "$root\unity-formal.log"
)
Write-Output 'Starting Unity project export'
$proc = Start-Process -FilePath "$editor\Unity.exe" -ArgumentList $editorArgs -WindowStyle Hidden -PassThru
$proc.WaitForExit()
$proc.Refresh()
if ($proc.ExitCode -ne 0) { throw "Unity export exited with code $($proc.ExitCode)" }

& $python "$root\inject_unity_runtime.py" --export $env:YL_ANDROID_EXPORT --bundle "$root\game-probe.zip"
if ($LASTEXITCODE -ne 0) { throw "Offline runtime injection failed with code $LASTEXITCODE" }
$sdkProperty = $env:ANDROID_HOME.Replace('\', '/')
Set-Content -LiteralPath "$env:YL_ANDROID_EXPORT\local.properties" -Value "sdk.dir=$sdkProperty" -Encoding ascii
}

Write-Output 'Starting Gradle Android package build'
$java = Join-Path $env:JAVA_HOME 'bin\java.exe'
$gradle = Join-Path $editor 'Data\PlaybackEngines\AndroidPlayer\Tools\gradle\lib\gradle-gradle-cli-main-9.3.1.jar'
& $java -Xmx128m -XX:ActiveProcessorCount=2 -classpath $gradle org.gradle.launcher.GradleMain --no-daemon --console=plain --info '-Dorg.gradle.internal.http.socketTimeout=45000' '-Dorg.gradle.internal.http.connectionTimeout=15000' -p $env:YL_ANDROID_EXPORT :launcher:assembleDebug 2>&1 | Out-File -LiteralPath "$root\gradle-formal.log" -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw "Gradle exited with code $LASTEXITCODE" }

$apk = "$env:YL_ANDROID_EXPORT\launcher\build\outputs\apk\debug\launcher-debug.apk"
Get-FileHash -LiteralPath $apk -Algorithm SHA256
