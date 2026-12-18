"""Actual 2.2, RC1, RC2, RC3, RC4, RC5, RC6, RC7, RC7.1 or RC7.2 upgrade and rollback for three disposable profiles, without model calls."""
import hashlib, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def tree(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def run(rc1=None,rc2=None,rc3=None,rc4=None,rc5=None,rc6=None,rc7=None,rc71=None,rc72=None):
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp).resolve()
        old=home/'old'
        zip_path=home/'old.zip'
        if rc72:
            zip_path=Path(rc72).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='bee4f06fdc47c4f1d8c1fda6035d0228eb0e44cfe2f3f22d49e1cce5c40bb02f':
                raise ValueError('expected original Mission 2.4 RC7.2 package')
        elif rc71:
            zip_path=Path(rc71).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='2363f5a7af5756ceddc2027d43f0816f603332e13adf88873ffb12b790dcf636':
                raise ValueError('expected original Mission 2.4 RC7.1 package')
        elif rc7:
            zip_path=Path(rc7).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='f2786e70a194919b39ee3c8cf31ea53436e54d02ee94ebf85785a3e2006c257e':
                raise ValueError('expected original Mission 2.4 RC7 package')
        elif rc6:
            zip_path=Path(rc6).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='7cddbc19398c6157f58215b55ee076accbad2b5abed1dbd947af604ec12f870c':
                raise ValueError('expected original Mission 2.4 RC6 package')
        elif rc5:
            zip_path=Path(rc5).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='bcb904c03e032bce2835552ad82beed8f338f1eda7e117e38fad651ec06fd61e':
                raise ValueError('expected original Mission 2.4 RC5 package')
        elif rc4:
            zip_path=Path(rc4).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='c90efa3b9a66d9f77a936f6e919542567db27d3b5cd47a03324d2c77e9916ff2':
                raise ValueError('expected original Mission 2.4 RC4 package')
        elif rc3:
            zip_path=Path(rc3).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='3a0e19b25c3bffaa7b6c9198e5a236de87b24f13a0038a73ff4e02c456d92dc7':
                raise ValueError('expected original Mission 2.4 RC3 package')
        elif rc2:
            zip_path=Path(rc2).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='b677563768b29f47aac716eee38a763fca49f97f282e61a9e90cc2fcaaa9fb8a':
                raise ValueError('expected original Mission 2.4 RC2 package')
        elif rc1:
            zip_path=Path(rc1).resolve(strict=True)
            if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='84b260f73777c215d724ab6c3b4f2c11f1d03f0bd9e8a102149de0e02f757df8':
                raise ValueError('expected original Mission 2.4 RC1 package')
        else:
            subprocess.run(['git','archive','-o',zip_path,'620c1ed'],cwd=ROOT,check=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(old)
        env=dict(os.environ,HOME=tmp,USERPROFILE=tmp,CODEX_HOME=str(home/'.codex'),
                 CLAUDE_CONFIG_DIR=str(home/'.claude'),MISSION_HOME=str(home/'state'),PYTHONUTF8='1')
        def call(path,*args):
            return subprocess.run([sys.executable,'-B',path,*args],env=env,cwd=home,
                                  capture_output=True,encoding='utf8',timeout=25,check=True).stdout
        installer=ROOT/'installer/install.py'
        for host,folder in [('codex','.codex'),('cc','.claude'),('gemini','.gemini/config')]:
            skills=home/folder/'skills'
            cli=skills/'mission/scripts/mission.py'
            task=home/host
            src=home/'input.json'
            plan=dict(mode='full',scope='offline',owner='tester',reply='yes',
                      agreement='fixture',approved=True,independent=True,cases={'x':'1'})
            if rc1 or rc2 or rc3 or rc4 or rc5 or rc6 or rc7 or rc71 or rc72:
                plan['contracts']=dict(x=dict(kind='tests',target=1,env='local'))
            src.write_text(json.dumps(plan))
            call(old/'installer/install.py','install',host)
            state=home/'state'
            state.mkdir(exist_ok=True)
            (state/(host+'.json')).write_text('{"learning":false}')
            (state/'learning').mkdir(exist_ok=True)
            (state/'learning'/'sentinel').write_bytes(b'keep')
            prefs=tree(state)
            original=tree(skills)
            pin=call(cli,'init',task,'--plan',src).split()[1]
            call(cli,'lock',task,'--pin',pin)
            call(cli,'pause',task,'--pin',pin)
            saved=tree(task)
            backup=json.loads(call(installer,'update',host).splitlines()[0])['backup']
            assert tree(skills)!=original
            for action in ['status','check']:
                assert json.loads(call(cli,action,task,'--pin',pin))['protocol']==('2.4' if rc1 or rc2 or rc3 or rc4 or rc5 or rc6 or rc7 or rc71 or rc72 else '2.2')
            assert tree(task)==saved and tree(state)==prefs
            assert call(cli,'resume',task,'--pin',pin).startswith('A')
            package=cli.parents[1]
            binding=json.loads((package/'binding.json').read_bytes())
            assert binding['version']==(ROOT/'VERSION').read_text().strip()
            help_script=cli.parent/'help.py'
            assert ('$', '/')[host!='codex']+'mission status' in call(help_script,host)
            help_review=call(help_script,host,'review')
            assert all(word in help_review for word in ('passed','skipped','failed'))
            assert call(cli,'pause',task,'--pin',pin).startswith('PAUSED')
            assert call(cli,'resume',task,'--pin',pin).startswith('A')
            assert json.loads(call(cli,'check',task,'--pin',pin))['phase']=='A'
            call(installer,'restore',host,'--backup',backup)
            assert tree(skills)==original and tree(state)==prefs
            call(cli,'check',task,'--pin',pin)
            print(host,'RC7.2' if rc72 else 'RC7.1' if rc71 else 'RC7' if rc7 else 'RC6' if rc6 else 'RC5' if rc5 else 'RC4' if rc4 else 'RC3' if rc3 else 'RC2' if rc2 else 'RC1' if rc1 else '2.2','lock -> RC read, help, pause, resume -> byte-identical rollback OK')


if __name__=='__main__':
    import argparse
    if not __debug__:
        raise SystemExit('assertions required')
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--rc1',type=Path)
    group.add_argument('--rc2',type=Path)
    group.add_argument('--rc3',type=Path)
    group.add_argument("--rc4",type=Path)
    group.add_argument("--rc5",type=Path)
    group.add_argument("--rc6",type=Path)
    group.add_argument("--rc7",type=Path)
    group.add_argument('--rc71',type=Path)
    group.add_argument('--rc72',type=Path)
    run(**vars(parser.parse_args()))
