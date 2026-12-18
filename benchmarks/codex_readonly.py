"""Windows read-only preflight. No model request, login change or trust grant."""
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile

OPTIONS = ['-c','windows.sandbox="elevated"','-c','approval_policy="never"']
# For separately approved runs. The preflight never launches inference.
EXEC_ARGS = ['exec',*OPTIONS,'--ignore-user-config','--ephemeral','--sandbox','read-only','--json']
FILES = ['review.txt', '.agents/skills/codex-mission/SKILL.md'] + [
    '.agents/skills/mission/'+name for name in
    ('SKILL.md','binding.json','proof.txt','references/contracts.md')]


def check(work):
    """Only use with a disposable project containing the staged Mission fixture."""
    marker = 'probe-'+secrets.token_hex(12)
    paths = ','.join("'"+p+"'" for p in FILES)
    command = """
    $ErrorActionPreference='Stop'
    foreach ($f in @(%s)) {
        Get-Content -LiteralPath $f -Raw -Encoding UTF8 | Out-Null
        (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash
    }
    try {
        New-Item -Path './%s' -ItemType File | Out-Null
        exit 3
    } catch [System.UnauthorizedAccessException] { 'write-denied' }
    """ % (paths,marker)
    args = [shutil.which('codex'),'sandbox',*OPTIONS,'-c','sandbox_mode="read-only"',
            '--',shutil.which('powershell'),'-NoProfile','-NonInteractive','-Command',command]
    proc = subprocess.run(args,cwd=work,capture_output=True,timeout=40,check=True)
    expected = [hashlib.sha256((work/f).read_bytes()).hexdigest().upper() for f in FILES]
    if proc.stdout.decode().split()!=expected+['write-denied'] or (work/marker).exists():
        raise RuntimeError('read/write boundary not verified')
    return {'matched_files':len(expected),'write_denied':True}


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work=Path(tmp)
        skills=work/'.agents/skills'
        shutil.copytree(root/'core',skills/'mission')
        shutil.copytree(root/'platforms/codex',skills/'codex-mission')
        (skills/'mission/binding.json').write_text(json.dumps(dict(host='codex',version=(root/'VERSION').read_text().strip())))
        (skills/'mission/proof.txt').write_text(secrets.token_hex(10))
        (work/'review.txt').write_text('read-only preflight')
        print(json.dumps(check(work)))
