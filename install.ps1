& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $root = "$env:LOCALAPPDATA\homectl"
    $app = "$root\app"
    $bin = "$root\bin"
    $tools = "$root\tools"
    $uv = "$tools\uv.exe"
    $cmd = "$bin\homectl.exe"
    $python = "$app\.venv\Scripts\pythonw.exe"
    New-Item -Type Directory -Force -Path $app,$bin,$tools,"$root\data" | Out-Null
    if (!(Test-Path $uv)) {
        $url = 'https://files.pythonhosted.org/packages/f9/9b/a91a9c60dcae0e1e3da06377d38f32118a523697d461fe41bc9f117ecf59/uv-0.11.8-py3-none-win_amd64.whl'
        Invoke-WebRequest -UseBasicParsing $url -OutFile "$tools\uv.zip"
        if ((Get-FileHash "$tools\uv.zip").Hash -ne '306c624c68d95dd7ea3647675323d72c1abc25f91c3e92ae4cd6f0f11b508726') { throw 'uv: SHA256 mismatch' }
        Expand-Archive "$tools\uv.zip" "$tools\wheel" -Force
        Copy-Item (Get-ChildItem "$tools\wheel" -Recurse -Filter uv.exe).FullName $uv
    }
    foreach ($file in 'wheel','uv.zip') {
        if (Test-Path "$tools\$file") { Remove-Item "$tools\$file" -Recurse -Force }
    }
    $source = $PSScriptRoot
    $stage = $null
    try {
        if (!$source) {
            $stage = Join-Path $env:TEMP ([guid]::NewGuid())
            New-Item -Type Directory -Path $stage | Out-Null
            Invoke-WebRequest -UseBasicParsing 'https://github.com/zhhc99/homectl/archive/refs/heads/main.zip' -OutFile "$stage\main.zip"
            Expand-Archive "$stage\main.zip" $stage
            $source = "$stage\homectl-main"
        }
        if (Test-Path $cmd) {
            & $cmd stop
            if ($LASTEXITCODE) { throw "homectl stop ($LASTEXITCODE)" }
        }
        if ($source -ne $app) {
            Copy-Item "$source\pyproject.toml","$source\uv.lock","$source\uninstall.ps1" $app -Force
            if (Test-Path "$app\src") { Remove-Item "$app\src" -Recurse -Force }
            Copy-Item "$source\src" $app -Recurse -Force
        }
    } finally {
        if ($stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
    Push-Location $app
    try {
        $py = '3.14'
        $scoop = Get-ChildItem "$HOME\scoop\apps\python\3.14.*\python.exe" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($scoop) { $py = $scoop.FullName }
        & $uv sync --quiet --frozen --python $py
        if ($LASTEXITCODE) { throw "uv sync ($LASTEXITCODE)" }
    } finally { Pop-Location }
    Copy-Item "$app\.venv\Scripts\homectl.exe" $cmd -Force
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $existing = Get-ScheduledTask -TaskName homectl -ErrorAction SilentlyContinue
    if ($existing) { $trigger.Enabled = $existing.Triggers[0].Enabled }
    $action = New-ScheduledTaskAction -Execute $python -Argument '-m homectl.cli daemon' -WorkingDirectory $app
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName homectl -Principal $principal -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    $path = [Environment]::GetEnvironmentVariable('Path','User')
    if ($path.Split(';') -notcontains $bin) {
        [Environment]::SetEnvironmentVariable('Path',"$bin;$path",'User')
    }
    $env:Path = "$bin;$env:Path"
    & $cmd start
    if ($LASTEXITCODE) { throw "homectl start ($LASTEXITCODE)" }
    & $cmd
}
