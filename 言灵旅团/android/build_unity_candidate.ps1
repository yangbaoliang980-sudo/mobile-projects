param(
    [string]$ExportDirectory = 'D:\YanlingAndroid\unity-export',
    [string]$LogFile = 'D:\YanlingAndroid\unity-gradle-build.log'
)
$ErrorActionPreference = 'Stop'
$buildRoot = 'D:\YanlingAndroid'
$env:JAVA_HOME = Join-Path $buildRoot 'tools\jdk'
$env:ANDROID_HOME = Join-Path $buildRoot 'tools\sdk'
$env:GRADLE_USER_HOME = Join-Path $buildRoot 'gradle-cache'
$javaCommand = Join-Path $env:JAVA_HOME 'bin\java.exe'
$gradleMain = 'C:\Program Files\Unity\Hub\Editor\6000.6.6f1\Editor\Data\PlaybackEngines\AndroidPlayer\Tools\gradle\lib\gradle-gradle-cli-main-9.3.1.jar'
$exportRoot = (Resolve-Path -LiteralPath $ExportDirectory).Path
& $javaCommand -Xmx128m -XX:ActiveProcessorCount=2 -classpath $gradleMain org.gradle.launcher.GradleMain --no-daemon --console=plain '-Dorg.gradle.internal.http.socketTimeout=30000' '-Dorg.gradle.internal.http.connectionTimeout=15000' -p $exportRoot :launcher:assembleDebug 2>&1 | Tee-Object -FilePath $LogFile
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$apkPath = Join-Path $exportRoot 'launcher\build\outputs\apk\debug\launcher-debug.apk'
Get-FileHash -LiteralPath $apkPath -Algorithm SHA256 | Format-List
