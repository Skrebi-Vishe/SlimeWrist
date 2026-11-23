param([Parameter(Mandatory=$true)][ValidateSet('Check','Accept','Revert')][string]$Action)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSEdition -eq 'Desktop'){$env:PSModulePath=Join-Path $PSHOME 'Modules'}
$root=[IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$gitExe=(Get-Command git.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
function Target([string]$relative){
    $path=[IO.Path]::GetFullPath((Join-Path $root $relative))
    if(-not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)){throw "Unsafe path: $relative"}
    return $path
}
function Git {
    $gitArguments=$args
    $result=& $gitExe -c ('safe.directory='+$root.Replace('\','/')) -C $root @gitArguments
    if($LASTEXITCODE -ne 0){throw ('Git failed: '+($gitArguments -join ' '))}
    return $result
}
$statePath=Target 'build\ai-redesign-baseline.json'
$state=Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
if($state.baseline -notmatch '^[a-f0-9]{40}$'){throw 'Invalid baseline commit'}
$null=Git @('cat-file','-e',($state.baseline+'^{commit}'))
$preview=Target '.design-preview'
if($preview -ne (Join-Path $root '.design-preview')){throw 'Invalid preview target'}
if($Action -eq 'Accept'){
    if((Git @('branch','--show-current')) -ne 'ai-redesign'){throw 'Switch to ai-redesign before accepting.'}
    $tag='ai-redesign-accepted-'+(Get-Date -Format 'yyyyMMdd-HHmmss')
    $null=Git @('tag',$tag)
    # Exact directory checked above; native PowerShell only. No broad cleanup.
    if(Test-Path -LiteralPath $preview){Remove-Item -LiteralPath $preview -Recurse -Force}
    Write-Output "Design accepted ($tag). Preview folder removed; rollback backup retained."
    exit 0
}
$rollback=Target 'tools\rollback_release.ps1'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $rollback -BackupPointer 'build\last-ai-redesign-backup.json' -CheckOnly
if($LASTEXITCODE -ne 0){throw 'Binary/source backup did not validate'}
if($Action -eq 'Check'){Write-Output "Git baseline and complete application backup OK: $($state.baseline)";exit 0}
if(Get-Process -Name SlimeWrist -ErrorAction SilentlyContinue){throw 'Close SlimeWrist before reverting. No process was stopped.'}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
$safety=Target ('build\ai-redesign-review-safety-'+$stamp)
New-Item -ItemType Directory -Path $safety -Force | Out-Null
$personal=@()
foreach($folder in @('','SlimeWrist-portable','release\SlimeWrist-portable','dist\SlimeWrist')){
    foreach($name in @('config.json','slimewrist.log')){
        $relative=if($folder){Join-Path $folder $name}else{$name}
        $path=Target $relative
        if(Test-Path -LiteralPath $path){
            $saved=Join-Path $safety $relative
            New-Item -ItemType Directory -Path (Split-Path -Parent $saved) -Force | Out-Null
            Copy-Item -LiteralPath $path -Destination $saved
            $personal+=@{path=$relative;hash=(Get-FileHash -LiteralPath $path).Hash}
        }
    }
}
$branch='saved-ai-redesign-'+$stamp
$null=Git @('switch','-c',$branch)
# Preserve later tracked/untracked work in a local safety branch before restoring.
$null=Git @('add','--all')
if(Git @('status','--porcelain')){$null=Git @('commit','-m','safety: preserve local work before reverting ai-redesign')}
$savedCommit=(Git @('rev-parse','HEAD')).Trim()
$restored='restored-before-ai-redesign-'+$stamp
$null=Git @('switch','-c',$restored)
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $rollback -BackupPointer 'build\last-ai-redesign-backup.json'
if($LASTEXITCODE -ne 0){throw "Application restore failed; source work preserved in $branch"}
# User explicitly requested full rollback. Keep it on a new branch, with every
# current source version preserved above; never reset/delete an existing branch.
$null=Git @('restore',('--source='+$state.baseline),'--staged','--worktree','--','.')
foreach($entry in $personal){
    Copy-Item -LiteralPath (Join-Path $safety $entry.path) -Destination (Target $entry.path) -Force
    if((Get-FileHash -LiteralPath (Target $entry.path)).Hash -ne $entry.hash){throw "Personal file changed: $($entry.path)"}
}
if(Git @('diff','--cached','--name-only')){$null=Git @('commit','-m','restore: complete pre-redesign baseline')}
@{savedBranch=$branch;savedCommit=$savedCommit;restoredBranch=$restored;baseline=$state.baseline;personalBackup=$safety} | ConvertTo-Json | Set-Content -LiteralPath (Target 'build\ai-redesign-reverted.json') -Encoding UTF8
Write-Output "Complete pre-redesign version restored on $restored."
Write-Output "Redesign and later work preserved on $branch. Personal settings retained."
