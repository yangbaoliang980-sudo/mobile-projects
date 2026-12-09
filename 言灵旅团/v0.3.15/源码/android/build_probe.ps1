param([int]$HeapMB = 1024)
$ErrorActionPreference = 'Stop'
$buildRoot = 'D:\YanlingAndroid'
if (-not (Test-Path -LiteralPath (Join-Path $buildRoot 'engine-probe'))) { throw 'Verified ASCII junction D:\YanlingAndroid is required' }
$toolRoot = Join-Path $buildRoot 'tools'
$env:JAVA_HOME = Join-Path $toolRoot 'jdk'
$env:ANDROID_HOME = Join-Path $toolRoot 'sdk'
$env:GRADLE_USER_HOME = Join-Path $buildRoot 'gradle-cache'
$gradleCommand = Join-Path $toolRoot 'gradle-8.13\bin\gradle.bat'
$probeRoot = Join-Path $buildRoot 'engine-probe'
$buildLog = Join-Path $PSScriptRoot 'probe-build.log'
& $gradleCommand --no-daemon --console=plain "-Dorg.gradle.jvmargs=-Xmx${HeapMB}m -XX:ActiveProcessorCount=2 -XX:+UseSerialGC -Dfile.encoding=UTF-8" -p $probeRoot :app:assembleDebug 2>&1 | Tee-Object -FilePath $buildLog
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$apkPath = Join-Path $probeRoot 'app\build\outputs\apk\debug\app-debug.apk'
Get-FileHash -LiteralPath $apkPath -Algorithm SHA256 | Format-List
