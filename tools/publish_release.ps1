# Builds SlimeWrist and publishes it as a GitHub release.
# The version comes from slimewrist/__init__.py, the release notes from CHANGELOG.md.
# Installed copies of SlimeWrist then offer the update to their users (never install it by themselves).
param([string]$Python = "python")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$repo = "Skrebi-Vishe/SlimeWrist"

# Runs gh quietly and returns its exit code. Windows PowerShell turns stderr of a program into
# an error when ErrorActionPreference is Stop, so checks like "not signed in" need Continue.
function Test-Gh([string[]]$GhArgs) {
  $old = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try { & gh @GhArgs *> $null; return $LASTEXITCODE } finally { $ErrorActionPreference = $old }
}

Write-Host "== SlimeWrist: выпуск новой версии ==" -ForegroundColor Cyan

# 1. GitHub CLI and sign-in
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
  Write-Host "Не найден GitHub CLI (gh). Устанавливаю через winget..." -ForegroundColor Yellow
  winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
  if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI не установился. Установите его с https://cli.github.com и запустите этот файл снова."
  }
}
if ((Test-Gh @("auth", "status")) -ne 0) {
  Write-Host "Нужно один раз войти в GitHub. Откроется браузер." -ForegroundColor Yellow
  gh auth login --hostname github.com --git-protocol https --web
  if ($LASTEXITCODE -ne 0) { throw "Вход в GitHub не выполнен." }
}

# 2. Version and notes
$init = Get-Content (Join-Path $root "slimewrist\__init__.py") -Raw -Encoding UTF8
if ($init -notmatch '__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"') { throw "Не нашёл __version__ в slimewrist\__init__.py" }
$version = $Matches[1]
$tag = "v$version"
Write-Host "Версия: $version" -ForegroundColor DarkCyan

if ((Test-Gh @("release", "view", $tag, "--repo", $repo)) -eq 0) {
  throw "Версия $tag уже выпущена. Поднимите номер версии в slimewrist\__init__.py и запустите снова."
}

$notes = "SlimeWrist $version"
$changelog = Join-Path $root "CHANGELOG.md"
if (Test-Path $changelog) {
  $text = Get-Content $changelog -Raw -Encoding UTF8
  $pattern = "(?ms)^## \[" + [regex]::Escape($version) + "\][^\r\n]*\r?\n(.*?)(?=^## \[|^\[[^\]]+\]:|\z)"
  $m = [regex]::Match($text, $pattern)
  if ($m.Success -and $m.Groups[1].Value.Trim()) { $notes = $m.Groups[1].Value.Trim() }
  else { Write-Host "В CHANGELOG.md нет записи для $version — описание будет коротким." -ForegroundColor Yellow }
}
$notes += "`n`n**Как установить:** скачайте ``SlimeWrist-portable.zip``, распакуйте и запустите ``SlimeWrist\SlimeWrist.exe``." +
  "`nУже установлен SlimeWrist 1.0.0 или новее — он сам предложит обновиться."
$notesFile = Join-Path $env:TEMP "slimewrist-release-notes.md"
[IO.File]::WriteAllText($notesFile, $notes, (New-Object Text.UTF8Encoding($false)))

# 3. Build
$started = Get-Date
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_release.ps1") -Python $Python
if ($LASTEXITCODE -ne 0) { throw "Сборка завершилась с ошибкой, выпуск отменён." }
$zip = Join-Path $root "release\SlimeWrist-portable.zip"
if (-not (Test-Path $zip) -or (Get-Item $zip).LastWriteTime -lt $started) { throw "Не найден свежий release\SlimeWrist-portable.zip" }
$assets = @($zip)
$setup = Join-Path $root "release\SlimeWrist-Setup.exe"
if ((Test-Path $setup) -and (Get-Item $setup).LastWriteTime -ge $started) { $assets += $setup }

# 4. Publish
Write-Host "Публикую $tag на GitHub..." -ForegroundColor DarkCyan
gh release create $tag @assets --repo $repo --target main --title "SlimeWrist $version" --notes-file $notesFile --latest
if ($LASTEXITCODE -ne 0) { throw "GitHub не принял выпуск." }
Remove-Item $notesFile -ErrorAction SilentlyContinue
Write-Host ""
Write-Host "Готово: https://github.com/$repo/releases/tag/$tag" -ForegroundColor Green
