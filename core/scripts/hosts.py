"""Mission host bindings and read-only upstream inspection. Python 3.10+."""
import argparse, datetime, hashlib, json, os, re, sys, urllib.request
from pathlib import Path
from storage import read,save as save_record
from evidence import need as require

CORE = Path(__file__).resolve().parents[1]
HOME = Path.home()
HOSTS = ('codex', 'cc', 'gemini')
BASE = 'c6a1d764ee9eb0308ee099e17c04e566c76128b9'
MAIN = 'pstack-poteto-mode/references/codex'
API = 'https://api.github.com/repos/cursor/plugins/'
TITLES = dict(codex='Codex Mission', cc='CC Mission', gemini='Gemini Mission')


def save(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    save_record(p,value)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cc_entry(reg):
    entries = [i for i in reg['plugins']['pstack@cursor-plugins'] if i['scope'] == 'user']
    require(len(entries) == 1, 'ambiguous Claude profile')
    return entries[0]


def references():
    # Stable capability IDs. Changes to prose cannot add an upstream dependency.
    return """architect arena blast-radius figure-it-out
    how in-your-own-words interrogate poteto-mode
    principle-attack-the-premise principle-explain-the-number principle-fix-root-causes principle-guard-the-context-window
    principle-outcome-oriented-execution reframe show-me-your-work tdd
    why""".split()


class Host:
    def __init__(self, name):
        require(name in HOSTS, 'unknown host')
        self.name = name
        self.prefix = 'harness/pstack/claude-code/' if name == 'cc' else 'pstack/'
        from preferences import get, check_host
        check_host(name)
        self.guide=get(name).get('pstack') if name!='cc' else None
        if self.guide:
            self.root=Path(self.guide)
        elif name == 'codex':
            self.root = Path(os.getenv('CODEX_HOME', HOME/'.codex'))/'skills'
        elif name == 'cc':
            self.profile = Path(os.getenv('CLAUDE_CONFIG_DIR', HOME/'.claude'))
            self.registry = self.profile/'plugins/installed_plugins.json'
            self.entry = cc_entry(read(self.registry))
            self.root = Path(self.entry['installPath'])
            require(self.root.is_absolute() and self.root.parent.name == 'pstack'
                    and self.root.parent.parent.name == 'cursor-plugins', 'unexpected CC cache')
        else:
            self.root = HOME/'.gemini/config/plugins/pstack'
        self.version = self.info(self.root)['version']
        require(re.fullmatch(r'\d+\.\d+\.\d+', self.version), 'invalid version')
        if name == 'cc':
            require(self.entry['version'] == self.version, 'Claude registry drift')
        key = str(self.profile if name == 'cc' else self.root).lower()
        self.state = Path(os.getenv('MISSION_HOME', HOME/'.mission'))/'updates'/name/hashlib.sha256(key.encode()).hexdigest()[:12]

    def info(self, root):
        if self.guide:
            return read(root/'plugin.json')
        if self.name == 'codex':
            return read(root/MAIN/'UPSTREAM.json')
        return read(root/('.claude-plugin/plugin.json' if self.name == 'cc' else 'plugin.json'))

    def routes(self, root=None):
        root = root or self.root
        out = {}
        for skill in references():
            if self.guide:
                cmd,path='guide:'+skill,root/'skills'/skill/'SKILL.md'
            elif self.name == 'codex':
                cmd, path = '$pstack-'+skill, root/('pstack-'+skill)/'SKILL.md'
            else:
                if self.name == 'gemini' and skill == 'swarm':
                    skill = 'pstack-swarm'
                cmd = ('/pstack:' if self.name == 'cc' else '/') + skill
                path = root/'skills'/skill/'SKILL.md'
            require(path.is_file() and path.resolve().is_relative_to(root.resolve()), 'missing or redirected '+cmd)
            out[cmd] = str(path)
        return dict(host=TITLES[self.name], integration='guide' if self.guide else 'native layout', version=self.info(root)['version'], root=str(root), routes=out)


def fetch(url):
    with urllib.request.urlopen(url, timeout=4) as f:
        data = f.read(16*1024*1024+1)
        require(len(data) <= 16*1024*1024, 'oversized response')
        return data


def tree(ref, prefix):
    require(re.fullmatch('[0-9a-f]{40}', ref), 'bad revision')
    result = json.loads(fetch(API+'git/trees/'+ref+'?recursive=1'))
    require(not result['truncated'], 'incomplete tree')
    files = {}
    for obj in result['tree']:
        if obj['path'].startswith(prefix) and obj['type'] != 'tree':
            rel = obj['path'][len(prefix):]
            require(obj['mode'] in ('100644','100755') and all(
                re.fullmatch(r'[a-zA-Z0-9_.@+ -]+', part) and not part.endswith(('.', ' '))
                and not (os.path.isreserved(part) if hasattr(os.path,'isreserved') else Path(part).is_reserved()) for part in rel.split('/')), 'unsafe path '+rel)
            files[rel] = obj['sha']
    require('plugin.json' in files and len(set(k.lower() for k in files)) == len(files), 'bad upstream tree')
    return files


def blob(h, rev, path, sha):
    from urllib.parse import quote
    data = fetch('https://raw.githubusercontent.com/cursor/plugins/'+rev+'/'+quote(h.prefix+path))
    require(git_hash(data) == sha, 'blob mismatch '+path)
    return data


def git_hash(data):
    return hashlib.sha1(b'blob %d\0' % len(data)+data).hexdigest()


def compare(h):
    if h.guide:
        latest=json.loads(fetch('https://raw.githubusercontent.com/cursor/plugins/main/pstack/plugin.json'))['version']
        tag=hashlib.sha256((h.version+'-'+latest).encode()).hexdigest()
        return dict(installed=h.version,latest=latest,token=tag,changed=[] if latest==h.version else ['version']),{},{}
    rev = json.loads(fetch(API+'commits/main'))['sha']
    active = h.state/'active.json'
    if h.name == 'codex':
        old = h.info(h.root)['commit']
    elif h.name == 'cc':
        old = h.entry['gitCommitSha']
    elif active.exists() and read(active):
        old = read(active)['revision']
    else:
        require(h.version == '0.15.51', 'Gemini baseline unknown')
        old = BASE
    before, after = tree(old,h.prefix), tree(rev,h.prefix)
    manifest = '.claude-plugin/plugin.json' if h.name == 'cc' else 'plugin.json'
    def version(ref, files):
        return json.loads(blob(h,ref,manifest,files[manifest]))['version']
    require(version(old,before) == h.version, 'baseline mismatch')
    latest = version(rev,after)
    require(re.fullmatch(r'\d+\.\d+\.\d+',latest), 'bad release')
    require(tuple(map(int,latest.split('.'))) >= tuple(map(int,h.version.split('.'))), 'upstream older')
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    def names(keys):
        return {p.split('/')[1] for p in keys if p.startswith('skills/') and p.count('/')>=2}
    a,b,t = names(before),names(after),names(changed)
    tag = hashlib.sha256(json.dumps([str(h.state),before,after],sort_keys=True).encode()).hexdigest()
    report = dict(host=h.name, installed=h.version, latest=latest, revision=rev, baseline=old,
                  token=tag, changed=changed, added=sorted(b-a), removed=sorted(a-b),
                  modified=sorted(t&a&b), mission=sorted(t & set(references())))
    return report,before,after


def inspect(h, auto=False):
    cache = h.state/'daily.json'
    today = datetime.date.today().isoformat()
    if auto and cache.exists() and read(cache).get('date') == today:
        return
    report,_,_ = compare(h)
    if auto:
        skip = h.state/'skip.json'
        save(cache,dict(date=today,token=report['token']))
        if not report['changed'] or (skip.exists() and read(skip)['token']==report['token']):
            return
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('host', choices=HOSTS)
    parser.add_argument('action',choices=['routes','check','auto','skip','apply','history','rollback','recover'])
    parser.add_argument('--confirm')
    args = parser.parse_args()
    from preferences import get
    if args.action=='auto' and not get(args.host)['updates']:
        return
    h = Host(args.host)
    if args.action == 'routes':
        return h.routes()
    if args.action in ('check','auto'):
        if args.action=='auto':
            import threading
            timer = threading.Timer(9, lambda: os._exit(0))
            timer.daemon = True
            timer.start()
        return inspect(h,args.action=='auto')
    if args.action == 'skip':
        require(re.fullmatch('[0-9a-f]{64}',args.confirm or ''), 'missing token')
        save(h.state/'skip.json',dict(token=args.confirm))
        return 'skipped'
    require(not h.guide and h.name!='codex','Update pstack through its own trusted installation')
    from release import manage
    return manage(h,args.action,args.confirm)


if __name__ == '__main__':
    try:
        result = main()
        if result:
            print(json.dumps(result, ensure_ascii=True))
    except Exception as exc:
        if sys.argv[2:3] == ['auto']:
            sys.exit(0)
        sys.exit('BLOCKED: '+str(exc))
