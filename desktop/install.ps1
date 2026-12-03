param([string]$Session)
$ErrorActionPreference = 'Stop'
$sessionGuid = [Guid]::Empty
if ($Session -and ![Guid]::TryParseExact($Session, 'D', [ref]$sessionGuid)) { throw 'Invalid session UUID' }
$installDir = Join-Path $env:LOCALAPPDATA 'Programs/TaskIntakeDesktop/0.16.0'
New-Item -Path $installDir -ItemType Directory -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'bin/需求助手/需求助手.exe') -Destination (Join-Path $installDir '需求助手.exe') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'bin/需求助手/_internal') -Destination $installDir -Recurse -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'intake.ico') -Destination (Join-Path $installDir 'intake.ico') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'licenses') -Destination $installDir -Recurse -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'THIRD_PARTY_NOTICES.md') -Destination $installDir -Force
$desktopConfig = @{}
if ($Session) { $desktopConfig.session = $sessionGuid.ToString('D') }
$desktopConfig | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $installDir 'desktop.json') -Encoding utf8
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) '需求助手.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $installDir '需求助手.exe'
$shortcut.WorkingDirectory = $installDir
$shortcut.IconLocation = (Join-Path $installDir 'intake.ico') + ',0'
$shortcut.Description = '跟随最近发言的 Codex 聊天，可手动切换查看需求、补问和进度。'
$shortcut.Save()
Write-Output ($installDir | ConvertTo-Json)
