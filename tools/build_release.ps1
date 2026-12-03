param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== SlimeWrist: сборка portable и установщика ==" -ForegroundColor Cyan
$python = (Get-Command $Python -ErrorAction Stop).Source

# The portable includes a prebuilt native bridge. Rebuild only when it is stale.
if($PSVersionTable.PSEdition -eq 'Desktop'){$env:PSModulePath=Join-Path $PSHOME 'Modules'}
$nativeDll=Join-Path $root 'slimewrist\assets\ambient_gpu.dll'
$nativeStamp=Join-Path $root 'slimewrist\assets\ambient_gpu.build.json'
$nativeReady=$false
if((Test-Path -LiteralPath $nativeDll) -and (Test-Path -LiteralPath $nativeStamp)) {
  try {
    $stamp=Get-Content -LiteralPath $nativeStamp -Raw | ConvertFrom-Json
    $nativeReady=($stamp.source_hash -eq (Get-FileHash -LiteralPath (Join-Path $root 'native\ambient_gpu.cpp')).Hash) -and ($stamp.dll_hash -eq (Get-FileHash -LiteralPath $nativeDll).Hash)
  } catch {$nativeReady=$false}
}
if(-not $nativeReady){& (Join-Path $root 'tools\build_native.ps1')}

Write-Host "Проверяю PyInstaller..." -ForegroundColor DarkCyan
& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
  & $python -m pip install pyinstaller
  if ($LASTEXITCODE -ne 0) { throw "Не удалось установить PyInstaller" }
}

foreach ($name in @("build\SlimeWrist", "dist\SlimeWrist")) {
  $target = [IO.Path]::GetFullPath((Join-Path $root $name))
  if ($target -ne (Join-Path $root $name)) { throw "Неверный каталог сборки" }
  if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
}
New-Item -ItemType Directory -Path (Join-Path $root "release") -Force | Out-Null

$icon = Join-Path $root "slimewrist\slimewrist.ico"
$args = @(
  "--noconfirm", "--clean", "--windowed",
  "--name", "SlimeWrist",
  "--icon", $icon,
  "--collect-all", "openvr",
  "--collect-all", "PIL",
  "--hidden-import", "flatbuffers",
  "--hidden-import", "slimewrist.pc.window",
  "--hidden-import", "slimewrist.panel_preview",
  "--add-data", "$root\slimewrist\icons;slimewrist\icons",
  "--add-data", "$icon;slimewrist",
  "--add-data", "$root\slimewrist\assets;slimewrist\assets",
  "main.py"
)
Write-Host "Собираю приложение..." -ForegroundColor DarkCyan
$originalPath = $env:PATH
# Сборщик должен брать системные DLL Windows, а не одноимённые библиотеки
# из сторонних программ (например, ICU из Poppler в окружении редактора).
$pythonDir = Split-Path -Parent $python
$env:PATH = "$pythonDir;$pythonDir\Scripts;$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\Wbem"
try {
  & $python -m PyInstaller @args
} finally {
  $env:PATH = $originalPath
}
if ($LASTEXITCODE -ne 0) { throw "PyInstaller завершился с ошибкой" }

$portable = Join-Path $root "release\SlimeWrist-portable"
$internal = [IO.Path]::GetFullPath((Join-Path $portable "_internal"))
if ($internal -ne (Join-Path $root "release\SlimeWrist-portable\_internal")) { throw "Неверный каталог библиотек" }
if (Get-Process SlimeWrist -ErrorAction SilentlyContinue | Where-Object Path -eq (Join-Path $portable "SlimeWrist.exe")) {
  throw "Закройте portable-версию SlimeWrist перед её обновлением"
}
if (Test-Path -LiteralPath $internal) { Remove-Item -LiteralPath $internal -Recurse -Force }
New-Item -ItemType Directory -Path $portable -Force | Out-Null
Copy-Item (Join-Path $root "dist\SlimeWrist\*") $portable -Recurse -Force
Copy-Item (Join-Path $root "README.md") (Join-Path $portable "README.md")
# The zip holds one folder, SlimeWrist\, with a clean build: «Extract here» never scatters
# files, and nothing from a run (settings, log, warm-up state) gets into a release.
$zip = Join-Path $root "release\SlimeWrist-portable.zip"
$package = Join-Path $root "release\package"
if (Test-Path -LiteralPath $package) { Remove-Item -LiteralPath $package -Recurse -Force }
$packageApp = Join-Path $package "SlimeWrist"
New-Item -ItemType Directory -Path $packageApp -Force | Out-Null
Copy-Item (Join-Path $root "dist\SlimeWrist\*") $packageApp -Recurse -Force
Copy-Item (Join-Path $root "README.md") (Join-Path $packageApp "README.md")
Compress-Archive -Path $packageApp -DestinationPath $zip -Force
Remove-Item -LiteralPath $package -Recurse -Force
$rootZip = Join-Path $root "SlimeWrist-portable.zip"
Copy-Item $zip $rootZip -Force

# Refresh the ready-to-run folder in the project root. The user's own files
# (settings, warm-up state, log) stay; only the program itself is replaced.
$app = Join-Path $root "SlimeWrist-portable"
$appInternal = [IO.Path]::GetFullPath((Join-Path $app "_internal"))
if ($appInternal -ne (Join-Path $root "SlimeWrist-portable\_internal")) { throw "Неверный каталог приложения" }
if (Get-Process SlimeWrist -ErrorAction SilentlyContinue | Where-Object Path -eq (Join-Path $app "SlimeWrist.exe")) {
  throw "Закройте SlimeWrist (папка SlimeWrist-portable) перед обновлением"
}
if (Test-Path -LiteralPath $appInternal) { Remove-Item -LiteralPath $appInternal -Recurse -Force }
New-Item -ItemType Directory -Path $app -Force | Out-Null
Copy-Item (Join-Path $root "dist\SlimeWrist\*") $app -Recurse -Force
Copy-Item (Join-Path $root "README.md") (Join-Path $app "README.md") -Force
Write-Host "Приложение обновлено: SlimeWrist-portable\SlimeWrist.exe" -ForegroundColor Green

$iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
# Inno Setup may be installed for all users or just for this one (winget does that)
foreach ($dir in @("${env:ProgramFiles(x86)}", "$env:ProgramFiles", "$env:LOCALAPPDATA\Programs")) {
  $candidate = Join-Path $dir "Inno Setup 6\ISCC.exe"
  if (-not $iscc -and $dir -and (Test-Path $candidate)) { $iscc = Get-Command $candidate }
}
$appVersion = (Select-String -Path (Join-Path $root "slimewrist\__init__.py") -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
if (-not $iscc -and $env:SLIMEWRIST_REQUIRE_SETUP) { throw "Inno Setup не найден, а установщик обязателен" }
if ($iscc) {
  $iss = Join-Path $root "release\SlimeWrist.iss"
  # the installer's own pictures, one per screen scale (tools/build_installer_art.py)
  $art = Join-Path $root "tools\installer"
  $wizardArt = (Get-ChildItem -Path $art -Filter "wizard-*.bmp" | Sort-Object Length | ForEach-Object { $_.FullName }) -join ","
  $smallArt = (Get-ChildItem -Path $art -Filter "small-*.bmp" | Sort-Object Length | ForEach-Object { $_.FullName }) -join ","
  @"
[Setup]
AppId={{A1B3C5D7-E9F1-4A3B-8C5D-7E9F1A3B5C7D}
AppName=SlimeWrist
AppVersion=$appVersion
DefaultDirName={localappdata}\Programs\SlimeWrist
DefaultGroupName=SlimeWrist
OutputDir=$root\release
OutputBaseFilename=SlimeWrist-Setup
SetupIconFile=$icon
UninstallDisplayIcon={app}\SlimeWrist.exe
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
; dark (Inno Setup 6.6+), one colour throughout; the logo pictures are transparent and lie on it
WizardStyle=modern dark
WizardImageFile=$wizardArt
WizardSmallImageFile=$smallArt
WizardImageAlphaFormat=premultiplied
WizardImageStretch=no
DisableWelcomePage=no
ShowLanguageDialog=auto
LanguageDetectionMethod=uilanguage

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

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
