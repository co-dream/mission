"""Ask fresh local CLIs for command metadata only. No user turn or model request."""
import argparse, secrets, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def matches(events, markers):
    # Match both name and per-run description, never a name in another profile.
    def walk(item):
        if isinstance(item,list):
            for child in item:
                yield from walk(child)
        elif isinstance(item,dict):
            name=item.get("name")
            if (isinstance(name,str) and name in markers and item.get("enabled",True)
                    and str(item.get("description","")).startswith(markers[name])):
                yield name
            for child in item.values():
                yield from walk(child)
    return set(walk(events)) == set(markers)


def probe(host,exe,alias,profile=False):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        env={k:v for k,v in os.environ.items() if k.upper() in
             ('SYSTEMROOT','WINDIR','COMSPEC','PATH','PATHEXT','TEMP','TMP','PROGRAMFILES','PROGRAMDATA')}
        env.update(HOME=tmp,USERPROFILE=tmp,CODEX_HOME=str(base/'.codex'),MISSION_HOME=str(base/'state'),
                   CLAUDE_CONFIG_DIR=str(base/'.claude'),APPDATA=str(base/'roaming'),LOCALAPPDATA=str(base/'local'),
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',DISABLE_AUTOUPDATER='1',
                   HTTP_PROXY='http://127.0.0.1:1',HTTPS_PROXY='http://127.0.0.1:1')
        for folder in ('local','roaming','work'):
            (base/folder).mkdir()
        work=base/'work'
        subprocess.run([sys.executable,'-B',str(ROOT/'installer/install.py'),'install',host],
                       env=env,cwd=work,check=True,capture_output=True)
        folders={'codex':'.codex','cc':'.claude','gemini':'.gemini/config'}
        skills=base/folders[host]/'skills'
        if host=='gemini' and profile:
            # Stage into a fresh workspace only. No config, credential or skill writes to the active profile.
            dest=work/'.agents/skills'
            shutil.copytree(skills,dest)
            skills=dest
            env=os.environ.copy()
        markers={name:'probe-'+secrets.token_hex(8) for name in ('mission',alias)}
        for name,token in markers.items():
            entry=skills/name/'SKILL.md'
            content=entry.read_text(encoding='utf8').replace('description: ','description: '+token+' ',1)
            entry.write_text(content,encoding='utf8')
        if host=='cc':
            opts=['-p','--input-format','stream-json','--output-format','stream-json','--verbose',
                  '--no-session-persistence']
            messages=[dict(type='control_request',request_id='probe',request=dict(subtype='initialize'))]
        else:
            opts=['app-server'] if host=='codex' else ['acp','--disable-telemetry','--log-file',str(base/'probe.log')]
            def rpc(i,method,**params):
                return dict(jsonrpc='2.0',id=i,method=method,params=params)
            client=dict(name='probe',version='1.0')
            if host=='codex':
                messages=[rpc(1,'initialize',clientInfo=client),dict(jsonrpc='2.0',method='initialized'),
                          rpc(2,'skills/list',cwds=[str(work)],forceReload=True)]
            else:
                messages=[rpc(1,'initialize',protocolVersion=1,clientCapabilities={},clientInfo=client),
                          rpc(2,'session/new',cwd=str(work),mcpServers=[])]
        import threading, queue, time
        q=queue.Queue()
        proc=subprocess.Popen([shutil.which(exe),*opts],cwd=work,env=env,stdin=subprocess.PIPE,
             stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8',errors='replace')
        def listen():
            for line in proc.stdout:
                q.put(line)
            q.put(None)
        reader=threading.Thread(target=listen,daemon=True)
        reader.start()
        try:
            received=[]
            for message in messages:
                proc.stdin.write(json.dumps(message)+'\n')
                proc.stdin.flush()
                if 'id' not in message and host!='cc':
                    continue
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    try:
                        line=q.get(timeout=1)
                    except queue.Empty:
                        continue
                    if line is None:
                        break
                    data=json.loads(line)
                    received.append(data)
                    if 'error' in data:
                        print(host,'error',str(data['error'].get('message',''))[:110])
                        return False
                    if host=='cc' or data.get('id')==message.get('id'):
                        break
            if host=='gemini':
                deadline=time.monotonic()+7
                while time.monotonic()<deadline:
                    try:
                        line=q.get(timeout=1)
                    except queue.Empty:
                        continue
                    if line is None:
                        break
                    event=json.loads(line)
                    received.append(event)
                    if matches(event.get('params',{}).get('update',{}).get('availableCommands',[]),markers):
                        break
                updates=[m.get('params',{}).get('update',{}) for m in received]
                received=[u['availableCommands'] for u in updates if u.get('sessionUpdate')=='available_commands_update'][-1:]
            found=matches(received,markers)
            print(host,'matched both fresh markers:',found)
            return found
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)
            reader.join(timeout=2)
            proc.stdout.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('hosts',nargs='*')
    parser.add_argument('--gemini-profile',action='store_true',help='Use active Antigravity ACP metadata with a temporary project')
    args=parser.parse_args()
    if set(args.hosts)-{'codex','cc','gemini'}:
        parser.error('expected codex, cc or gemini')
    results=[]
    for h,cmd,entry in [('codex','codex','codex-mission'),('cc','claude','cc-mission'),('gemini','agy','gemini-mission')]:
        if not args.hosts or h in args.hosts:
            results.append(probe(h,cmd,entry,args.gemini_profile))
    sys.exit(int(not all(results)))
