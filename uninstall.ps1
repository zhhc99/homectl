$ErrorActionPreference = 'Stop'
$root = "$env:LOCALAPPDATA\homectl"
$bin = "$root\bin"
if (Test-Path "$bin\homectl.exe") {
    & "$bin\homectl.exe" tailnet off
    if ($LASTEXITCODE) { throw '关闭远程面板失败' }
    & "$bin\homectl.exe" stop
    if ($LASTEXITCODE) { throw '停止失败' }
}
if (Get-ScheduledTask -TaskName homectl -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName homectl -Confirm:$false
}
$path = [Environment]::GetEnvironmentVariable('Path','User')
[Environment]::SetEnvironmentVariable('Path', (($path.Split(';') | Where-Object { $_ -ne $bin }) -join ';'), 'User')
foreach ($dir in 'bin','app','tools') {
    if (Test-Path "$root\$dir") { Remove-Item "$root\$dir" -Recurse -Force }
}
Write-Output '已卸载'
