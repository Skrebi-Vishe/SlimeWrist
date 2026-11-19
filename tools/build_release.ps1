$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== SlimeWrist: сборка portable и установщика ==" -ForegroundColor Cyan
$python = (Get-Command python -ErrorAction Stop).Source

Write-Host "Проверяю PyInstaller..." -ForegroundColor DarkCyan
& $python -m pip install --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Не удалось установить PyInstaller" }

Remove-Item (Join-Path $root "build"), (Join-Path $root "dist"), (Join-Path $root "release") -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path (Join-Path $root "release") | Out-Null

$icon = Join-Path $root "slimewrist\slimewrist.ico"
$args = @(
  "--noconfirm", "--clean", "--windowed",
  "--name", "SlimeWrist",
  "--icon", $icon,
  "--collect-all", "openvr",
  "--collect-all", "PIL",
  "--collect-all", "PySide6",
  "--hidden-import", "flatbuffers",
  "--add-data", "$root\slimewrist\icons;slimewrist\icons",
  "--add-data", "$icon;slimewrist",
  "main.py"
)
Write-Host "Собираю приложение..." -ForegroundColor DarkCyan
& $python -m PyInstaller @args
if ($LASTEXITCODE -ne 0) { throw "PyInstaller завершился с ошибкой" }

$portable = Join-Path $root "release\SlimeWrist-portable"
Copy-Item (Join-Path $root "dist\SlimeWrist") $portable -Recurse
Copy-Item (Join-Path $root "README.md") (Join-Path $portable "README.md")
$zip = Join-Path $root "release\SlimeWrist-portable.zip"
Compress-Archive -Path "$portable\*" -DestinationPath $zip -Force
$rootZip = Join-Path $root "SlimeWrist-portable.zip"
Copy-Item $zip $rootZip -Force

$iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($iscc) {
  $iss = Join-Path $root "release\SlimeWrist.iss"
  @"
[Setup]
AppId={{A1B3C5D7-E9F1-4A3B-8C5D-7E9F1A3B5C7D}
AppName=SlimeWrist
AppVersion=1.0.0
DefaultDirName={localappdata}\Programs\SlimeWrist
DefaultGroupName=SlimeWrist
OutputDir=$root\release
OutputBaseFilename=SlimeWrist-Setup
SetupIconFile=$icon
UninstallDisplayIcon={app}\SlimeWrist.exe
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "$root\dist\SlimeWrist\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\SlimeWrist"; Filename: "{app}\SlimeWrist.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\SlimeWrist"; Filename: "{app}\SlimeWrist.exe"; WorkingDir: "{app}"
"@ | Set-Content -Path $iss -Encoding UTF8
  & $iscc.Source $iss
  if ($LASTEXITCODE -ne 0) { throw "Inno Setup завершился с ошибкой" }
  Write-Host "Установщик создан в release\SlimeWrist-Setup.exe" -ForegroundColor Green
} else {
  Write-Host "Inno Setup не найден: создан portable ZIP. Для установщика установите Inno Setup и запустите этот файл снова." -ForegroundColor Yellow
}

Write-Host "Portable ZIP: release\SlimeWrist-portable.zip" -ForegroundColor Green
Write-Host "Копия в папке проекта: SlimeWrist-portable.zip" -ForegroundColor Green
