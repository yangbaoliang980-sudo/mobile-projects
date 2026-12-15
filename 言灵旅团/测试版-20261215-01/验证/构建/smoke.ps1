#requires -Version 7.0
param([Parameter(Mandatory)][string]$Game, [ValidateRange(30,600)][int]$TimeoutSec=105)
$ErrorActionPreference = 'Stop'
if (!$IsWindows) { throw 'Use pwsh on Windows.' }
$src = (Get-Item -LiteralPath $Game).FullName
if (!(Test-Path -LiteralPath "$src\Start-Yanling.cmd")) { throw 'Missing game launcher.' }
if (Get-Process -Name Brigade -ErrorAction Ignore) { throw 'Unity log in use. Use a clean runner.' }
$root = Join-Path (Split-Path -Parent $src) ("yl-smoke-" + [guid]::NewGuid().ToString('N'))
if ($root.StartsWith($src+'\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Game cannot contain TEMP.' }
$null = New-Item -ItemType Directory -Path $root
$cmd = $null
$unity = $null
try {
    & robocopy.exe $src $root /E /XJ /XD "$src\Save" /R:1 /W:1 /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) { throw "Game copy failed ($LASTEXITCODE)." }
    $global:LASTEXITCODE = 0
    if (Test-Path -LiteralPath "$root\Save") { throw 'Unexpected root Save' }
    if ((Get-ChildItem -LiteralPath $root -Recurse -File -Force | Measure-Object).Count -ne 6006) { throw 'Incomplete smoke copy' }
    $exe = "$root\Player\Brigade.exe"
    $company,$product = Get-Content -LiteralPath "$root\Player\Brigade_Data\app.info" -Encoding utf8
    $log = "$env:USERPROFILE\AppData\LocalLow\$company\$product\Player.log"
    $demo = "$root\Save\study-adventure\demo\collection.anki2"
    # Start-Yanling.cmd does not forward -batchmode. Check the real GUI without sending input.
    $oldLog = Get-Item -LiteralPath $log -ErrorAction Ignore
    $start = [datetime]::UtcNow
    $cmd = Start-Process -FilePath $env:ComSpec -ArgumentList '/d /c Start-Yanling.cmd' -WorkingDirectory $root -PassThru
    $good = 0
    $lastCheck = 0
    $window = $engine = $ready = $false
    while (([datetime]::UtcNow - $start).TotalSeconds -lt $TimeoutSec) {
        Start-Sleep -Seconds 2
        if ($cmd.HasExited) { throw "Launcher exited early ($($cmd.ExitCode))." }
        if (!$unity) {
            $unity = Get-Process -Name Brigade -ErrorAction Ignore | Where-Object Path -eq $exe | Select-Object -First 1
            if (!$unity) {
                $elapsed = [int]([datetime]::UtcNow - $start).TotalSeconds
                if ($elapsed - $lastCheck -ge 10) {
                    $lastCheck = $elapsed
                    Get-Process -Name python,Brigade,UnityCrashHandler64 -ErrorAction Ignore | ForEach-Object {
                        Write-Host "Waiting: process=$($_.Name) path=$($_.Path) title=$($_.MainWindowTitle)"
                    }
                    Write-Host "Expected $exe; launched=$(!$cmd.HasExited) Save=$(Test-Path "$root\Save")"
                }
                continue
            }
        }
        $unity.Refresh()
        if ($unity.HasExited) { throw "Unity exited early ($($unity.ExitCode))." }
        $window = ($unity.MainWindowHandle -ne 0 -and $unity.Responding)
        $ready = (Get-Item -LiteralPath $demo -ErrorAction Ignore).Length -gt 0
        $engine = $false
        $playerLog = Get-Item -LiteralPath $log -ErrorAction Ignore
        if ($playerLog -and ($playerLog.LastWriteTimeUtc -ge $start -or $playerLog.CreationTimeUtc -ge $start -or !$oldLog)) {
            $trace = Get-Content -LiteralPath $log -Raw -Encoding utf8
            if ($trace -match '(?im)^\s*(?:[\w.]*Exception\b|Fatal error|Crash!!!|Failed to initialize|Could not load (?:file or )?assembly|GfxDevice: failed)') {
                throw "Unity startup error $($Matches[0].Trim())"
            }
            $engine = $trace -match 'Initialize engine version'
        }
        $spent = [int]([datetime]::UtcNow - $start).TotalSeconds
        if ($spent - $lastCheck -ge 10) {
            $lastCheck = $spent
            $session = (Get-Item -LiteralPath "$root\Save\study-adventure\session.sqlite" -ErrorAction Ignore).Length
            Write-Host "elapsed=$spent window=$window log=$engine bytes=$($playerLog.Length) demo=$ready sessionBytes=$session"
        }
        if ($window -and $ready -and $engine) { $good++ } else { $good = 0 }
        if ($good -ge 5) {
            Write-Host "PASS Start-Yanling.cmd -> Brigade.exe PID $($unity.Id), responsive main window, fresh Unity log and demo database."
            return
        }
    }
    if ($playerLog) {
        Get-Content -LiteralPath $log -Tail 60 | Select-String 'Initialize engine|Renderer:|Exception|Error|Failed|GfxDevice|Direct3D|Unload'
    }
    throw "Startup timed out after $TimeoutSec s (responsive window=$window, Unity log=$engine, demo=$ready)."
} finally {
    if ($unity -and !$unity.HasExited) {
        [void]$unity.CloseMainWindow()
        [void]$unity.WaitForExit(5000)
    }
    if ($cmd -and !$cmd.WaitForExit(3000)) { $cmd.Kill($true); [void]$cmd.WaitForExit(5000) }
    Get-Process -Name Brigade,python,UnityCrashHandler64 -ErrorAction Ignore |
        Where-Object { $_.Path -and $_.Path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) } |
        ForEach-Object { $_.Kill(); [void]$_.WaitForExit(5000) }
    Remove-Item -LiteralPath $root -Recurse -Force
}
