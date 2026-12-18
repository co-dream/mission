"""Stage an approved, project-local DEV01 trial. No inference or global installation."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FOLDERS={'codex':'.codex','cc':'.claude','gemini':'.gemini/config'}


def run(*cmd,cwd,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,capture_output=True,encoding='utf8',timeout=30)
    if p.returncode:
        raise ValueError(p.stderr+p.stdout)
    return p.stdout.strip()


def stage(work,host,model,reply,approval,*,host_authorization,init_cli=None):
    if not approval.startswith(reply) or not reply or not host_authorization.strip():
        raise ValueError('record the actual approval and its affirmative prefix')
    work=work.resolve()
    work.mkdir(parents=True,exist_ok=False)
    run('git','init','-q',cwd=work)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        env=dict(os.environ,HOME=tmp,USERPROFILE=tmp,CODEX_HOME=str(base/'.codex'),
                 CLAUDE_CONFIG_DIR=str(base/'.claude'),MISSION_HOME=str(base/'state'))
        run(sys.executable,'-B',ROOT/'installer/install.py','install',host,cwd=base,env=env)
        skills=work/('.claude' if host=='cc' else '.agents')/'skills'
        shutil.copytree(base/FOLDERS[host]/'skills',skills)
    for name in ['TASK.md','legacy.py','checkpoint.py','acceptance.py']:
        shutil.copy2(HERE/name,work/name)
    cli=(skills/'mission/scripts/mission.py').relative_to(work).as_posix()
    def sha(name):
        return hashlib.sha256((work/name).read_bytes()).hexdigest()
    frozen={k:sha(k) for k in ['TASK.md','acceptance.py','checkpoint.py',cli]}
    candidate=dict(host=host,model=model,effort='default',available=True,permitted=True,
                   quota_ok=True,budget_ok=True,tools=['read','write'])
    ctx=dict(host=host,model=model,effort='default',category='code',difficulty='standard',
             runtime='dev01-win',local=True,project=str(work),public_data=False,topics=[],
             candidates=[candidate],dispatch=True,requires=['read','write'])
    from acceptance import CASES
    execution=dict(runner='host',inputs=frozen,host=dict(approved=True,authorization=host_authorization,
                       entry='acceptance.py',case='suite',tests=list(CASES),timeout=15))
    plan=dict(max_retries=1,execution=execution,limits=dict(parents=1,builders=1,reviewers=1,source='fixture',unit='offline'),mode='full',owner='DEV01-builder',scope='disposable project only, one builder, one retry, one reviewer',
              reply=reply,authorization=approval,agreement=(work/'TASK.md').read_text(encoding='utf8'),
              approved=True,independent=True,risks=['integration'],learning=ctx,
              cases={'suite':'all 9 frozen acceptance examples pass, none skipped'},
              contracts={'suite':dict(kind='tests',target=9,env='local')})
    (work/'input.json').write_text(json.dumps(plan,ensure_ascii=False),encoding='utf8')
    cmd=[sys.executable,'-X','utf8','-B',cli]
    pin=run(*cmd[:-1],init_cli or cli,'init','gate','--plan','input.json',cwd=work).split()[1]
    run(*cmd,'preflight','gate','--pin',pin,'--runner','host',cwd=work)
    dispatch=run(*cmd,'lock','gate','--pin',pin,cwd=work)
    advice=json.loads((work/'gate/advice.json').read_text(encoding='utf8'))
    key=advice['routing']['selected']
    if key!=host+'/'+model+'/default' or 'DISPATCH '+key+' '+advice['ticket'] not in dispatch:
        raise ValueError('invalid advice')
    (work/'trial.json').write_text(json.dumps(dict(cli=cli,pin=pin,frozen=frozen,legacy=sha('legacy.py'))))
    print(host,key,'DISPATCH verified',flush=True)
    return advice['ticket']
