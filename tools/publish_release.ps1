# Publishes a new SlimeWrist release. The build runs on GitHub's own Windows machine
# (.github/workflows/release.yml), so nothing large is uploaded from this PC.
# The version comes from slimewrist/__init__.py on GitHub, the notes from CHANGELOG.md.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$repo = "Skrebi-Vishe/SlimeWrist"

# Runs gh and returns its exit code. Windows PowerShell turns a program's stderr into
# an error when ErrorActionPreference is Stop, so such checks run with Continue.
function Invoke-Gh([string[]]$GhArgs, [switch]$Quiet) {
  $old = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    # Out-Host: gh's own output must not become part of the returned exit code
    if ($Quiet) { & gh @GhArgs *> $null } else { & gh @GhArgs | Out-Host }
    return $LASTEXITCODE
  } finally { $ErrorActionPreference = $old }
}

Write-Host "== SlimeWrist: выпуск новой версии ==" -ForegroundColor Cyan

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
  Write-Host "Не найден GitHub CLI (gh). Устанавливаю через winget..." -ForegroundColor Yellow
  winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
  if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI не установился. Установите его с https://cli.github.com и запустите этот файл снова."
  }
}
if ((Invoke-Gh @("auth", "status") -Quiet) -ne 0) {
  Write-Host "Нужно один раз войти в GitHub. Откроется браузер." -ForegroundColor Yellow
  if ((Invoke-Gh @("auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web")) -ne 0) {
    throw "Вход в GitHub не выполнен."
  }
}

# The version that GitHub will build: the one in the repository, not in this folder.
$init = & gh api "repos/$repo/contents/slimewrist/__init__.py" -H "Accept: application/vnd.github.raw" 2>$null
if ($LASTEXITCODE -ne 0 -or ($init -join "`n") -notmatch '__version__\s*=\s*"([^"]+)"') {
  throw "Не удалось узнать версию на GitHub."
}
$version = $Matches[1]
Write-Host "Версия на GitHub: $version" -ForegroundColor DarkCyan
if ((Invoke-Gh @("release", "view", "v$version", "--repo", $repo) -Quiet) -eq 0) {
  throw "Версия v$version уже выпущена. Сначала поднимите номер версии и отправьте изменения на GitHub."
}

Write-Host "Запускаю сборку на GitHub..." -ForegroundColor DarkCyan
if ((Invoke-Gh @("workflow", "run", "release.yml", "--repo", $repo, "--ref", "main")) -ne 0) {
  throw "Не удалось запустить сборку на GitHub."
}
Write-Host ""
Write-Host "Сборка запущена (5–10 минут). Жду её, чтобы подписать архив вашим ключом..." -ForegroundColor DarkCyan
Write-Host "Ход сборки: https://github.com/$repo/actions/workflows/release.yml"
Start-Sleep -Seconds 15
$runId = (& gh run list --repo $repo --workflow release.yml --limit 1 --json databaseId --jq ".[0].databaseId" 2>$null)
if (-not $runId) { throw "Не нашёл запущенную сборку на GitHub." }
if ((Invoke-Gh @("run", "watch", "$runId", "--repo", $repo, "--exit-status")) -ne 0) {
  throw "Сборка на GitHub не прошла. Подробности: https://github.com/$repo/actions"
}

# The author's signature: the archive is signed here, with the secret key that never leaves this PC.
# Copies of SlimeWrist that check signatures install only a signed archive.
$python = (Get-Command python -ErrorAction SilentlyContinue)
$python = if ($python) { $python.Source } else { "py" }
$work = Join-Path $env:TEMP "SlimeWrist-sign-$version"
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory -Path $work | Out-Null
if ((Invoke-Gh @("release", "download", "v$version", "--repo", $repo, "--pattern", "SlimeWrist-portable.zip", "--dir", $work)) -ne 0) {
  throw "Не удалось скачать архив выпуска для подписи."
}
$zip = Join-Path $work "SlimeWrist-portable.zip"
& $python "$root\tools\sign_release.py" sign $zip
if ($LASTEXITCODE -ne 0) { throw "Архив не подписан. Выпуск есть, но обновление по кнопке его не поставит, пока нет подписи." }
if ((Invoke-Gh @("release", "upload", "v$version", "$zip.sig", "--repo", $repo, "--clobber")) -ne 0) {
  throw "Подпись не загрузилась на GitHub."
}
Write-Host ""
Write-Host "Готово: версия $version выпущена и подписана." -ForegroundColor Green
Write-Host "https://github.com/$repo/releases" -ForegroundColor Green
