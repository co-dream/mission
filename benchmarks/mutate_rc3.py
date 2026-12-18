"""Require a clean positive control and an assertion failure for each isolated fault."""
from pathlib import Path
import os,shutil,subprocess,sys,tempfile

ROOT=Path(__file__).resolve().parents[1]
FAULTS=[
    ('mission','            recheck_native(s,doc,role,','            if False: recheck_native(s,doc,role,','test_rc3_release.Release.test_peer'),
    ('evidence','and value[1:]==[0,0]','and True','test_rc3_matrix.Matrix.test_no_skip'),
    ('challenge',"spec['approved'] is True","True",'test_challenge.Challenge.test_policy'),
    ('mission','if attempt.get("status")=="INTERRUPTED":','if False:','test_rc3_release.Release.test_interruption'),
    ('billing',"if mode in ('off','on-demand'):","if mode=='off':",'test_rc3_matrix.Matrix.test_cost'),
    ('coach',"if len(notes)>=12:","if False:",'test_rc3_release.Release.test_limits'),
    ('compat',"required or mode=='strict'","mode=='strict'",'test_rc3_matrix.Matrix.test_fallback'),
    ('execution','dumps(rows,ensure_ascii=False,allow_nan=False)','dumps(rows,ensure_ascii=False,allow_nan=True)','test_rc3_matrix.Matrix.test_encoding'),
]


def run(faults=FAULTS):
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp).resolve()
        for name in ('core','config','tests'):
            shutil.copytree(ROOT/name,base/name,ignore=shutil.ignore_patterns('__pycache__'))
        def check(*cases):
            return subprocess.run([sys.executable,'-X','utf8','-B','-m','unittest',*cases],
                cwd=base/'tests',env=dict(os.environ,MISSION_HOME=str(base/'state'),PYTHONUTF8='1'),
                capture_output=True,text=True,encoding='utf8',timeout=90)
        control=check(*(x[-1] for x in faults))
        if control.returncode or f'Ran {len(faults)} tests' not in control.stderr:
            raise RuntimeError(control.stderr)
        for module,old,new,case in faults:
            f=base/'core/scripts'/(module+'.py')
            source=f.read_text(encoding='utf8')
            if source.count(old)!=1 or old==new:
                raise RuntimeError(module+' target')
            f.write_text(source.replace(old,new),encoding='utf8')
            result=check(case)
            f.write_text(source,encoding='utf8')
            if result.returncode!=1 or 'AssertionError' not in result.stderr or 'ERROR:' in result.stderr:
                raise RuntimeError(module+result.stderr)
            print('caught',module,case)


if __name__=='__main__':
    run()
