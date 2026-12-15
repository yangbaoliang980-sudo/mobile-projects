#requires -Version 7.0
param([Parameter(Mandatory)][string]$Game)
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or $env:GITHUB_ACTIONS -ne 'true') { throw 'Disposable Windows runner only' }
$src = (Get-Item -LiteralPath $Game).FullName
if (Test-Path "$src\Save") { throw "Not fresh" }
if (Get-Process -Name Brigade -ErrorAction Ignore) { throw 'Require a clean runner' }
$env:YL_CANDIDATE_DEMO_ONLY = '1'
$games = @()
try {
    foreach ($i in 1,2) {
        $d = Join-Path (Split-Path $src) ('parallel-' + [guid]::NewGuid().ToString('N'))
        $null = New-Item -ItemType Directory -Path $d
        $games += @{root=$d; idx=$i; visible=$false; ready=$false; good=0}
        & robocopy.exe $src $d /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP
        if ($LASTEXITCODE -ge 8) { throw 'Copy failed' }
        $global:LASTEXITCODE=0
    }
    $timer = [Diagnostics.Stopwatch]::StartNew()
    foreach ($g in $games) {
        $g.cmd = Start-Process -FilePath $env:ComSpec -ArgumentList '/d /c Start-Yanling.cmd' -WorkingDirectory $g.root -PassThru
    }
    while ($timer.Elapsed.TotalSeconds -lt 180) {
        Start-Sleep -Milliseconds 500
        $both=$true
        foreach ($g in $games) {
            if ($g.cmd.HasExited) { throw "Instance $($g.idx) exited early" }
            $unity = Get-Process -Name Brigade -ErrorAction Ignore | Where-Object Path -eq "$($g.root)\Player\Brigade.exe" | Select-Object -First 1
            $responsive = $unity -and $unity.MainWindowHandle -and $unity.Responding
            $demo = (Get-Item -LiteralPath "$($g.root)\Save\study-adventure\demo\collection.anki2" -ErrorAction Ignore).Length -gt 0
            if ($responsive -and !$g.visible) {
                $g.visible=$true
                Write-Host "Instance $($g.idx) window ms=$($timer.ElapsedMilliseconds) workingSetMiB=$([Math]::Round($unity.WorkingSet64/1MB))"
            }
            if ($demo -and !$g.ready) {
                $g.ready=$true
                Write-Host "Instance $($g.idx) demo ms=$($timer.ElapsedMilliseconds)"
            }
            if ($responsive -and $demo) { $g.good++ } else { $g.good=0 }
            if ($g.good -lt 6) { $both=$false }
        }
        if ($both) {
            Write-Host "PASS dual responsive windows with separate demo collections ms=$($timer.ElapsedMilliseconds)"
            return
        }
    }
    throw 'Dual launch timeout'
} finally {
    foreach ($g in $games) {
        Get-Process Brigade -ErrorAction Ignore | Where-Object Path -eq "$($g.root)\Player\Brigade.exe" | ForEach-Object { [void]$_.CloseMainWindow() }
    }
    foreach ($g in $games) {
        if ($g.cmd -and !$g.cmd.WaitForExit(10000)) { $g.cmd.Kill($true); [void]$g.cmd.WaitForExit(5000) }
        Remove-Item -LiteralPath $g.root -Recurse -Force
    }
}
