"""User-owned settings outside replaceable skill directories."""
import argparse, json, os, re, shutil
from pathlib import Path
from uuid import uuid4

CORE = Path(__file__).resolve().parents[1]
HOSTS = ('codex','cc','gemini')
MODES = ('single','smart','manual','hybrid')
PREFS = ('balanced','quality','economy','custom')
STATE = Path(os.getenv('MISSION_HOME') or Path.home()/'.mission')
DEFAULTS = CORE/'defaults.json' if (CORE/'defaults.json').exists() else CORE.parent/'config/defaults.json'


MODELS = r'(?:gpt-|o[134](?:-|$)|claude-|gemini-|opus|sonnet|haiku|deepseek-|grok-|unknown)[a-z0-9._-]{0,65}'


def model_id(value):
    if not isinstance(value, str) or not re.fullmatch(MODELS, value):
        raise ValueError('use a public model id or unknown')
    return value


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def validate(h,c):
    if h not in HOSTS or c['mode'] not in MODES or c['preference'] not in PREFS:
        raise ValueError('invalid host, routing mode or preference')
    if any(type(c[n]) is not bool for n in ('learning','share','public_data','updates')):
        raise ValueError('expected boolean options')
    if c['cost_display'] not in ('off','on-demand','detailed','always') or c['pstack_mode'] not in ('auto','strict','builtin'):
        raise ValueError('invalid display or integration mode')
    w=c['weights']
    if not isinstance(w,list) or len(w)!=5 or not all(type(i) is int and i>=0 for i in w) or sum(w)!=100:
        raise ValueError('five nonnegative integer weights must sum to 100')
    if c['mode']=='manual' and (not (c.get('manual') or '').startswith(h+'/') or len(c['manual'].split('/'))!=3 or not all(x.strip() for x in c['manual'].split('/'))):
        raise ValueError('manual needs --manual host/model/effort on this host')
    if c.get('pstack') and not Path(c['pstack']).is_absolute():
        raise ValueError('pstack path must be absolute')
    return c


def check_host(h):
    binding=CORE/'binding.json'
    if binding.exists() and load(binding)['host']!=h:
        raise ValueError('host differs from installed entry')


def get(h):
    check_host(h)
    if h not in HOSTS:
        raise ValueError('unknown host')
    path=STATE/(h+'.json')
    return validate(h,load(DEFAULTS) | (load(path) if path.is_file() else {}))


def configure(h, **values):
    changes={k:v for k,v in values.items() if v is not None}
    c=validate(h,get(h) | changes)
    STATE.mkdir(parents=True,exist_ok=True)
    path=STATE/(h+'.json')
    tmp=STATE/(uuid4().hex+'.tmp')
    explicit=(load(path) if path.is_file() else {}) | changes
    tmp.write_text(json.dumps(explicit,indent=2)+'\n',encoding='utf8')
    if path.exists():
        shutil.copy2(path,STATE/(h+'-'+uuid4().hex+'.bak'))
    tmp.replace(path)
    return c


def restrict(ctx):
    # Revocations apply immediately. New permissions never widen a locked plan.
    c=get(ctx['host'])
    ctx=dict(ctx)
    profile=STATE/(ctx['host']+'.json')
    if c['cost_display']=='off' and profile.is_file() and load(profile).get('cost_display')=='off':
        ctx['cost_display']='off'
    for option in ('learning','share','public_data'):
        flag='enable_'+option
        ctx[flag]=c[option] and ctx.get(flag,option=='learning') is True
    ctx['public_data']=ctx['enable_public_data'] and ctx.get('public_data') is True
    return ctx


def policy(ctx):
    h=ctx['host']
    c=get(h)
    mode=ctx.get('mode_override',c['mode'])
    if mode not in MODES or (mode=='hybrid' and c['mode']!='hybrid'):
        raise ValueError('hybrid requires explicit opt-in')
    if mode not in (c['mode'],'single') and not (c['mode']=='hybrid' and mode=='smart'):
        raise ValueError('change restricted mode in setup first')
    ctx=dict(ctx)
    dispatch=bool(ctx.get('dispatch') or ctx.get('candidates'))
    if mode=='single' and dispatch:
        raise ValueError('Single uses the current model only. Do not delegate.')
    if ctx.get('cross_host') and (mode!='hybrid' or ctx.get('hybrid_approved') is not True):
        raise ValueError('cross-host needs Hybrid and explicit per-task approval')
    ctx['cross_host']=bool(ctx.get('cross_host'))
    ctx['routing_mode']=mode
    ctx['cost_display']=c['cost_display']
    pref=ctx.get('preference_override',c['preference'])
    if pref not in PREFS:
        raise ValueError('unknown preference')
    if mode=='manual' and dispatch:
        ctx['only']=c['manual']
    ctx['policy']='manual' if ctx.get('only') else {'balanced':'auto','custom':'auto'}.get(pref,pref)
    ctx.pop('custom_weights',None)
    if pref=='custom':
        ctx['custom_weights']=c['weights']
    for option in ('learning','share','public_data'):
        ctx['enable_'+option]=c[option] and ctx.get(option,True) is True
    ctx['public_data']=ctx['enable_public_data'] and ctx.get('public_data') is True
    return ctx


def main():
    p=argparse.ArgumentParser()
    p.add_argument('host',choices=HOSTS)
    p.add_argument('--mode',choices=MODES)
    p.add_argument('--preference',choices=PREFS)
    p.add_argument('--cost-display',choices=('off','on-demand','detailed','always'))
    p.add_argument('--pstack-mode',choices=('auto','strict','builtin'))
    p.add_argument('--manual')
    p.add_argument('--weights',type=int,nargs=5)
    p.add_argument('--pstack',type=lambda v:str(Path(v).resolve()))
    for opt in ('share','public_data','learning','updates'):
        p.add_argument('--'+opt.replace('_','-'),action=argparse.BooleanOptionalAction,default=None)
    args=vars(p.parse_args())
    h=args.pop('host')
    print(json.dumps(configure(h,**args) if any(x is not None for x in args.values()) else get(h),indent=2))


if __name__=='__main__':
    main()
