param([switch]$CheckOnly,[string]$BackupPointer='build\last-design-backup.json')
$ErrorActionPreference='Stop'
if($PSVersionTable.PSEdition -eq 'Desktop'){$env:PSModulePath=Join-Path $PSHOME 'Modules'}
$root=[IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
function Target([string]$relative) {
    $path=[IO.Path]::GetFullPath((Join-Path $root $relative))
    if(-not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)){throw "Неверный путь: $relative"}
    return $path
}
$pointer=Get-Content -LiteralPath (Target $BackupPointer) -Raw | ConvertFrom-Json
$backup=Target $pointer.folder
if(-not $backup.StartsWith((Target 'build')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Неверный каталог копии'}
$manifest=Get-Content -LiteralPath (Join-Path $backup 'rollback.json') -Raw | ConvertFrom-Json
$archive=Join-Path $backup 'SlimeWrist-portable.zip'
if((Get-FileHash -LiteralPath $archive).Hash -ne $manifest.archive_hash){throw 'Архив резервной копии повреждён'}
foreach($entry in $manifest.sources){
    $null=Target $entry.path
    $saved=[IO.Path]::GetFullPath((Join-Path $backup ('sources\'+$entry.path)))
    if(-not $saved.StartsWith($backup+'\sources\',[StringComparison]::OrdinalIgnoreCase)){throw 'Неверный путь исходника'}
    if((Get-FileHash -LiteralPath $saved).Hash -ne $entry.hash){throw "Резервная копия повреждена: $($entry.path)"}
}
foreach($relative in $manifest.added){$null=Target $relative}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip=[IO.Compression.ZipFile]::OpenRead($archive)
try {
    foreach($entry in $zip.Entries){$null=Target ('build\rollback-content\'+$entry.FullName)}
} finally {$zip.Dispose()}
if($CheckOnly){Write-Output 'Резервная копия проверена. Восстановление доступно.';exit 0}
if(Get-Process -Name SlimeWrist -ErrorAction SilentlyContinue){throw 'Сначала закройте SlimeWrist и повторите откат.'}
$safety=Target ('build\before-rollback-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $safety -Force | Out-Null
$unpack=Join-Path $safety 'unpack'
Expand-Archive -LiteralPath $archive -DestinationPath $unpack
if(-not (Test-Path -LiteralPath (Join-Path $unpack 'SlimeWrist.exe'))){throw 'В архиве нет приложения'}
$personal=@{}
foreach($folder in @('','SlimeWrist-portable','release\SlimeWrist-portable','dist\SlimeWrist')){
    foreach($name in @('config.json','slimewrist.log')){
        $relative=if($folder){Join-Path $folder $name}else{$name}
        $path=Target $relative
        if(Test-Path -LiteralPath $path){$personal[$relative]=(Get-FileHash -LiteralPath $path).Hash}
    }
}
foreach($entry in $manifest.sources){
    $dest=Target $entry.path
    if(Test-Path -LiteralPath $dest){
        $saved=Join-Path $safety ('sources\'+$entry.path)
        New-Item -ItemType Directory -Path (Split-Path -Parent $saved) -Force | Out-Null
        Copy-Item -LiteralPath $dest -Destination $saved
    }
    New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $backup ('sources\'+$entry.path)) -Destination $dest -Force
}
foreach($relative in $manifest.added){
    $dest=Target $relative
    if(Test-Path -LiteralPath $dest){
        $saved=Join-Path $safety ('added\'+$relative)
        New-Item -ItemType Directory -Path (Split-Path -Parent $saved) -Force | Out-Null
        Move-Item -LiteralPath $dest -Destination $saved
    }
}
foreach($folder in @('SlimeWrist-portable','release\SlimeWrist-portable','dist\SlimeWrist')){
    $dest=Target $folder
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    $saved=Join-Path $safety $folder
    New-Item -ItemType Directory -Path $saved -Force | Out-Null
    $internal=Target ($folder+'\_internal')
    if(Test-Path -LiteralPath $internal){Move-Item -LiteralPath $internal -Destination (Join-Path $saved '_internal')}
    foreach($name in @('SlimeWrist.exe','README.md')){
        $current=Join-Path $dest $name
        if(Test-Path -LiteralPath $current){Copy-Item -LiteralPath $current -Destination $saved}
        Copy-Item -LiteralPath (Join-Path $unpack $name) -Destination $current -Force
    }
    Copy-Item -LiteralPath (Join-Path $unpack '_internal') -Destination $dest -Recurse -Force
}
foreach($file in @('SlimeWrist-portable.zip','release\SlimeWrist-portable.zip')){Copy-Item -LiteralPath $archive -Destination (Target $file) -Force}
foreach($file in $personal.Keys){if((Get-FileHash -LiteralPath (Target $file)).Hash -ne $personal[$file]){throw "Изменён личный файл: $file"}}
Write-Output 'Предыдущая версия восстановлена. Ваши настройки сохранены.'
Write-Output "Версия до отката сохранена: $safety"
