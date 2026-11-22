"""Exercise the rollback helper in an isolated dummy project, never the installed app."""
import tempfile,subprocess,json,hashlib,shutil
from pathlib import Path
from zipfile import ZipFile
source=Path(__file__).resolve().parent/'rollback_release.ps1'
with tempfile.TemporaryDirectory(prefix='slimewrist-rollback-') as temporary:
    root=Path(temporary)
    (root/'tools').mkdir()
    shutil.copy2(source,root/'tools/rollback_release.ps1')
    backup=root/'build/steamvr-backup-fixture'
    (backup/'sources/slimewrist').mkdir(parents=True)
    (root/'slimewrist').mkdir()
    (root/'slimewrist/theme.py').write_bytes(b'after')
    (root/'slimewrist/new_bridge.py').write_bytes(b'added')
    (backup/'sources/slimewrist/theme.py').write_bytes(b'before')
    archive=backup/'SlimeWrist-portable.zip'
    with ZipFile(archive,'w') as z:
        z.writestr('SlimeWrist.exe',b'before-exe')
        z.writestr('README.md',b'before-readme')
        z.writestr('_internal/probe.txt',b'before-library')
    (backup/'rollback.json').write_text(json.dumps({'archive_hash':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'sources':[{'path':'slimewrist/theme.py','hash':hashlib.sha256(b'before').hexdigest()}],
        'added':['slimewrist/new_bridge.py']}),encoding='utf-8')
    (root/'build/last-design-backup.json').write_text(json.dumps({'folder':'build/steamvr-backup-fixture'}),encoding='utf-8')
    (root/'build/last-live-ambient-backup.json').write_text(json.dumps({'folder':'build/steamvr-backup-fixture'}),encoding='utf-8')
    for relative in ('SlimeWrist-portable','release/SlimeWrist-portable','dist/SlimeWrist'):
        folder=root/relative
        (folder/'_internal').mkdir(parents=True)
        (folder/'SlimeWrist.exe').write_bytes(b'after-exe')
        (folder/'_internal/probe.txt').write_bytes(b'after-library')
        (folder/'config.json').write_bytes(b'personal-config')
    for options in (['-CheckOnly'],['-CheckOnly','-BackupPointer','build/last-live-ambient-backup.json'],['-BackupPointer','build/last-live-ambient-backup.json']):
        result=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(root/'tools/rollback_release.ps1'),*options],capture_output=True)
        assert result.returncode==0,result.stderr.decode(errors='replace')
    assert (root/'slimewrist/theme.py').read_bytes()==b'before'
    assert not (root/'slimewrist/new_bridge.py').exists()
    assert list((root/'build').glob('before-rollback-*/added/slimewrist/new_bridge.py'))
    for relative in ('SlimeWrist-portable','release/SlimeWrist-portable','dist/SlimeWrist'):
        folder=root/relative
        assert (folder/'SlimeWrist.exe').read_bytes()==b'before-exe'
        assert (folder/'_internal/probe.txt').read_bytes()==b'before-library'
        assert (folder/'config.json').read_bytes()==b'personal-config'
    assert list((root/'build').glob('before-rollback-*/unpack/SlimeWrist.exe'))
print('Rollback rehearsal OK: three copies restored, sources restored, personal settings preserved.')
