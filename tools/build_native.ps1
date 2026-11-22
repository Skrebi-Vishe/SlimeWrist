$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if($PSVersionTable.PSEdition -eq 'Desktop'){$env:PSModulePath=Join-Path $PSHOME 'Modules'}
$compilerRoot='C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC'
$compiler=Get-ChildItem -LiteralPath $compilerRoot -Directory | Sort-Object Name -Descending | Select-Object -First 1
$sdk='C:\Program Files (x86)\Windows Kits\10'
$version=(Get-ChildItem -LiteralPath (Join-Path $sdk 'Include') -Directory | Sort-Object Name -Descending | Select-Object -First 1).Name
$previousPath=$env:PATH;$previousInclude=$env:INCLUDE;$previousLib=$env:LIB
try {
 $env:PATH=(Join-Path $compiler.FullName 'bin\Hostx64\x64')+';'+$env:SystemRoot+'\System32;'+$env:SystemRoot
 $env:INCLUDE=(Join-Path $compiler.FullName 'include')+';'+((@('ucrt','shared','um','winrt','cppwinrt') | ForEach-Object {Join-Path $sdk ('Include\'+$version+'\'+$_)}) -join ';')
 $env:LIB=(Join-Path $compiler.FullName 'lib\x64')+';'+(Join-Path $sdk ('Lib\'+$version+'\um\x64'))+';'+(Join-Path $sdk ('Lib\'+$version+'\ucrt\x64'))
 New-Item -ItemType Directory -Path (Join-Path $root 'build\native') -Force | Out-Null
 & (Join-Path $compiler.FullName 'bin\Hostx64\x64\cl.exe') /nologo /std:c++17 /EHsc /O2 /MT /LD /DWIN32_LEAN_AND_MEAN /DUNICODE /D_UNICODE (Join-Path $root 'native\ambient_gpu.cpp') ('/Fo'+(Join-Path $root 'build\native\ambient_gpu.obj')) ('/Fe'+(Join-Path $root 'slimewrist\assets\ambient_gpu.dll')) /link ('/IMPLIB:'+(Join-Path $root 'build\native\ambient_gpu.lib')) d3d11.lib dxgi.lib d3dcompiler.lib windowsapp.lib
 if($LASTEXITCODE -ne 0){throw 'Native ambient build failed'}
 $stamp=@{source_hash=(Get-FileHash -LiteralPath (Join-Path $root 'native\ambient_gpu.cpp')).Hash;dll_hash=(Get-FileHash -LiteralPath (Join-Path $root 'slimewrist\assets\ambient_gpu.dll')).Hash}
 $stamp | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'slimewrist\assets\ambient_gpu.build.json') -Encoding UTF8
} finally {$env:PATH=$previousPath;$env:INCLUDE=$previousInclude;$env:LIB=$previousLib}
