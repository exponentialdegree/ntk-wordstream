param([Parameter(Mandatory=$true)][string]$Installer)
$ErrorActionPreference = 'Stop'
$Installer=(Resolve-Path $Installer).Path
# NSIS /D must be the final argument. The runner TEMP directory is used for isolation.
$dest=Join-Path $env:RUNNER_TEMP ('ntk-wordstream-check-' + [guid]::NewGuid().ToString('N'))
$app=$null
try {
    $install=Start-Process -FilePath $Installer -ArgumentList "/S /D=$dest" -Wait -PassThru
    if ($install.ExitCode -ne 0) { throw "Installer exit $($install.ExitCode)." }
    if (!(Test-Path (Join-Path $dest 'payload/engine/ggml-base-q5_1.bin'))) { throw 'Offline model was absent after installation.' }
    $all=@(Get-ChildItem -LiteralPath $dest -File -Filter '*.exe' | Where-Object {$_.Name -notmatch '^uninstall'})
    if ($all.Count -ne 1) { throw 'Installed desktop executable missing or ambiguous.' }
    python desktop/smoke-sidecar.py (Join-Path $dest 'payload')
    if ($LASTEXITCODE -ne 0) { throw "Installed app helper smoke failed ($LASTEXITCODE)." }
    $app=Start-Process $all[0].FullName -PassThru
    $deadline=(Get-Date).AddSeconds(75)
    do {
        if ($app.HasExited) { throw 'Installed app exited before opening its window.' }
        Start-Sleep -Milliseconds 400
        $app.Refresh()
    } while ($app.MainWindowHandle -eq 0 -and (Get-Date) -lt $deadline)
    if ($app.MainWindowHandle -eq 0 -or $app.MainWindowTitle -ne 'NTK Wordstream') {
        throw "Wordstream did not open its expected window. Found title '$($app.MainWindowTitle)'."
    }
    $healthy = $false
    do {
        try {
            $state=Invoke-RestMethod 'http://127.0.0.1:17841/api/status' -TimeoutSec 2
            $healthy=$state.app -eq 'ntk-wordstream' -and $state.offlineReady
        } catch { Start-Sleep -Milliseconds 400 }
    } while (!$healthy -and (Get-Date) -lt $deadline)
    if (!$healthy) { throw 'Wordstream helper was not ready after starting the GUI.' }
    if (!$app.CloseMainWindow() -or !$app.WaitForExit(15000)) { throw 'Wordstream did not exit after closing its window.' }
    $stillRunning=$false
    try { Invoke-RestMethod 'http://127.0.0.1:17841/api/status' -TimeoutSec 2 | Out-Null; $stillRunning=$true } catch {}
    if ($stillRunning) { throw 'Wordstream did not clean up the local listener.' }
    Write-Output 'Installed window opened, bundled helper was ready, and the listener closed.'
} finally {
    if ($app -and !$app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
    $uninstaller=Join-Path $dest 'uninstall.exe'
    if (Test-Path $uninstaller) {
        $removed=Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru
        if ($removed.ExitCode -ne 0) { throw "Uninstaller exit $($removed.ExitCode)." }
    } elseif (Test-Path $dest) {
        throw 'NSIS did not provide an uninstaller.'
    }
}
