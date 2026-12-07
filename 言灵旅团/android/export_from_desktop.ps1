param(
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [ValidateSet('com.yanlingbrigade.gameacceptance','com.yanlingbrigade.gamecandidate')]
    [string]$Package = 'com.yanlingbrigade.gameacceptance',
    [switch]$BuildApk
)

$ErrorActionPreference = 'Stop'
$mobile = Split-Path -Parent $PSScriptRoot
$desktop = Join-Path (Split-Path -Parent $mobile) '言灵旅团-学习成长体验版'
$python = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
$output = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $output) {
    if (@(Get-ChildItem -LiteralPath $output -Force).Count) { throw '请为本次构建指定一个空目录。' }
} else {
    New-Item -ItemType Directory -Path $output | Out-Null
}
& $python -B -X utf8 (Join-Path $desktop 'sync_mobile_layout.py') --mobile $mobile
if ($LASTEXITCODE -ne 0) { throw '同步电脑项目的界面失败。' }
& $python -B -X utf8 (Join-Path $desktop 'sync_mobile_layout.py') --mobile $mobile --check
if ($LASTEXITCODE -ne 0) { throw '电脑和手机的界面文件校验失败。' }

$project = Join-Path $mobile 'UnityProject'
$shortProject = Get-Item -LiteralPath 'D:/YanlingMobileUnity' -ErrorAction SilentlyContinue
if ($shortProject -and $shortProject.Target -eq $project) { $project = $shortProject.FullName }
$editor = Join-Path $env:ProgramFiles 'Unity/Hub/Editor/6000.6.6f1/Editor/Unity.exe'
$log = $output.TrimEnd([IO.Path]::DirectorySeparatorChar) + '.unity.log'
$oldOutput = $env:YL_ANDROID_EXPORT
$oldPackage = $env:YL_ANDROID_PACKAGE
try {
    $env:YL_ANDROID_EXPORT = $output
    $env:YL_ANDROID_PACKAGE = $Package
    $run = Start-Process $editor -ArgumentList "-batchmode -nographics -quit -job-worker-count 1 -projectPath `"$project`" -buildTarget Android -executeMethod BrigadeAndroidBuild.Export -logFile `"$log`"" -WindowStyle Hidden -PassThru -Wait
    if ($run.ExitCode -ne 0) { throw "Android 导出失败。查看 $log" }
    $inventory = Join-Path $PSScriptRoot 'shared-layout.json'
    Copy-Item -LiteralPath $inventory -Destination (Join-Path $output 'shared-layout.json')
    if ($BuildApk) {
        $inputDirectory = Join-Path $output 'build-input'
        $bundle = Join-Path $inputDirectory 'game-probe.zip'
        & $python -B -X utf8 (Join-Path $PSScriptRoot 'prepare_game_probe.py') --output $bundle --receipt (Join-Path $inputDirectory 'backend-receipt.json')
        if ($LASTEXITCODE -ne 0) { throw '打包 Android 游戏内容失败。' }
        $runtimeArgs = @('--export', $output, '--bundle', $bundle)
        if ($Package -eq 'com.yanlingbrigade.gameacceptance') { $runtimeArgs += '--offline-acceptance' }
        & $python -B -X utf8 (Join-Path $PSScriptRoot 'inject_unity_runtime.py') @runtimeArgs
        if ($LASTEXITCODE -ne 0) { throw '装配 Android 运行时失败。' }
        & (Join-Path $PSScriptRoot 'build_unity_candidate.ps1') -ExportDirectory $output -LogFile ($output + '.gradle.log')
        if ($LASTEXITCODE -ne 0) { throw 'Android APK 构建失败。' }
    }
    Write-Output $output
} finally {
    $env:YL_ANDROID_EXPORT = $oldOutput
    $env:YL_ANDROID_PACKAGE = $oldPackage
}
