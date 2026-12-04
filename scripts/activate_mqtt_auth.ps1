$ErrorActionPreference = 'Stop'

$conf = 'C:\Program Files\mosquitto\mosquitto.conf'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$passwordFile = Join-Path $project 'configs\mosquitto.passwd'
$credentialsFile = Join-Path $project 'configs\mqtt_credentials.json'
$liveTest = Join-Path $project 'scripts\check_live_mqtt_auth.py'

foreach ($path in @($conf, $passwordFile, $credentialsFile, $liveTest)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Missing required file: $path"
    }
}

$python = (Get-Command python -ErrorAction Stop).Source

$original = [System.IO.File]::ReadAllText($conf)
$pattern = '(?m)^allow_anonymous[ \t]+true[ \t]*\r?$'
$matches = [regex]::Matches($original, $pattern)
if ($matches.Count -ne 1 -or $original -match '(?m)^password_file[ \t]+') {
    throw 'Unexpected active broker configuration. No changes made.'
}

$passwordPath = $passwordFile.Replace('\', '/')
$replacement = "allow_anonymous false`r`npassword_file $passwordPath"
$updated = [regex]::Replace($original, $pattern, $replacement)
# The service account is LocalSystem; sandbox-created files can lack this ACE.
& icacls.exe $passwordFile /grant:r '*S-1-5-18:(R)' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not grant LocalSystem read access to the password file.' }
$backup = "$conf.before-mqtt-auth-$(Get-Date -Format 'yyyyMMdd-HHmmss').bak"
Copy-Item -LiteralPath $conf -Destination $backup -ErrorAction Stop

try {
    [System.IO.File]::WriteAllText($conf, $updated, (New-Object System.Text.UTF8Encoding($false)))
    Restart-Service -Name mosquitto -ErrorAction Stop
    (Get-Service -Name mosquitto).WaitForStatus('Running', [TimeSpan]::FromSeconds(30))

    & $python $liveTest
    if ($LASTEXITCODE -ne 0) { throw 'Live broker or MQTT message test failed.' }

    $dashboardReady = $false
    $deadline = (Get-Date).AddSeconds(30)
    do {
        try {
            $dashboard = Invoke-RestMethod -Uri 'http://127.0.0.1:5000/api/status' -TimeoutSec 3
            if ($dashboard.mqtt_connected -and $dashboard.esp32_online) {
                $dashboardReady = $true
                break
            }
        } catch {
            # Flask may still be reconnecting after the broker restart.
        }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    if (-not $dashboardReady) {
        throw 'Dashboard did not reconnect to MQTT and ESP32 within 30 seconds.'
    }

    Write-Output 'ESP32, AI and Dashboard reconnected: True'
    Write-Output "Backup: $backup"
} catch {
    $failure = $_.Exception.Message
    Copy-Item -LiteralPath $backup -Destination $conf -Force -ErrorAction Stop
    if ((Get-Service -Name mosquitto).Status -eq 'Running') {
        Restart-Service -Name mosquitto -ErrorAction Stop
    } else {
        Start-Service -Name mosquitto -ErrorAction Stop
    }
    throw "Authentication activation failed and broker configuration was restored: $failure"
}
