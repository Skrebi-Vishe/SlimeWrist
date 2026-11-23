"""Rehearse accept AND full rollback in a disposable repo with tiny fake binaries."""
import hashlib,json,shutil,subprocess,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix='review-rehearsal-',dir=ROOT/'build') as folder:
        root=Path(folder)
        def write(name,data):
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(data.encode() if isinstance(data,str) else data)
            return p
        def git(*args):
            return subprocess.run(['git','-c','safe.directory='+root.as_posix(),'-C',str(root),*args],capture_output=True,text=True,check=True).stdout.strip()
        def action(name):
            result=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(root/'build/review-ai-redesign.ps1'),'-Action',name],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45)
            if result.returncode:raise AssertionError(result.stdout+'\n'+result.stderr)
        git('init');git('config','user.name','Rollback rehearsal');git('config','user.email','test@localhost')
        write('.gitignore','build/\n.design-preview/\nSlimeWrist-portable/\nrelease/\ndist/\n*.zip\n')
        write('slimewrist/fixture.py','before')
        write('config.json','{"personal":true}')
        (root/'tools').mkdir()
        shutil.copy2(ROOT/'tools/rollback_release.ps1',root/'tools/rollback_release.ps1')
        git('add','.');git('commit','-m','backup')
        baseline=git('rev-parse','HEAD');git('switch','-c','ai-redesign')
        write('slimewrist/fixture.py','after');write('slimewrist/new.py','new design')
        git('add','.');git('commit','-m','redesign')
        # User changed something after the redesign: full rollback must preserve it.
        write('slimewrist/user-later.py','later work');write('config.json','{"personal":"changed"}')
        backup=root/'build/backup';backup.mkdir(parents=True)
        archive=backup/'SlimeWrist-portable.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for name,content in [('SlimeWrist.exe',b'old exe'),('README.md',b'old readme'),('_internal/fixture.dll',b'old lib')]:z.writestr(name,content)
        write('build/backup/sources/slimewrist/fixture.py','before')
        digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest().upper()
        manifest={'archive_hash':digest(archive),'sources':[{'path':'slimewrist/fixture.py','hash':digest(backup/'sources/slimewrist/fixture.py')}],'added':['slimewrist/new.py']}
        write('build/backup/rollback.json',json.dumps(manifest))
        write('build/last-ai-redesign-backup.json',json.dumps({'folder':'build/backup'}))
        write('build/ai-redesign-baseline.json',json.dumps({'baseline':baseline}))
        shutil.copy2(ROOT/'tools/design_review.ps1',root/'build/review-ai-redesign.ps1')
        for directory in ('SlimeWrist-portable','release/SlimeWrist-portable','dist/SlimeWrist'):
            write(directory+'/SlimeWrist.exe',b'new exe');write(directory+'/README.md','new readme')
            write(directory+'/_internal/fixture.dll',b'new lib');write(directory+'/config.json','{"keep":1}')
        write('.design-preview/example.png',b'preview')
        action('Check');action('Accept')
        assert not (root/'.design-preview').exists()
        action('Revert')
        assert (root/'slimewrist/fixture.py').read_text()=='before'
        assert not (root/'slimewrist/new.py').exists()
        assert not (root/'slimewrist/user-later.py').exists()
        assert json.loads((root/'config.json').read_text())=={'personal':'changed'}
        state=json.loads((root/'build/ai-redesign-reverted.json').read_text(encoding='utf-8-sig'))
        assert git('show',state['savedBranch']+':slimewrist/user-later.py')=='later work'
        for directory in ('SlimeWrist-portable','release/SlimeWrist-portable','dist/SlimeWrist'):
            assert (root/directory/'SlimeWrist.exe').read_bytes()==b'old exe'
            assert (root/directory/'_internal/fixture.dll').read_bytes()==b'old lib'
            assert json.loads((root/directory/'config.json').read_text())=={'keep':1}
        print('Accept + full Git/source/binary rollback OK. Later work and personal settings preserved.')


if __name__=='__main__':main()
