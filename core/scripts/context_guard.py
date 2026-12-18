"""Offline Claude session checks. Do not retain prompts or tool payloads."""
import argparse
import json
import sys
from pathlib import Path


def local_args():
    """Arguments only. The operator still checks the plan and authorizes launch."""
    return ['--strict-mcp-config','--mcp-config','{"mcpServers":{}}',
            '--tools','Read,Write,Edit,Agent,Glob,Grep,SendMessage']


def inspect(paths, parent, agent):
    if not paths or not parent or not agent:
        raise ValueError('need Claude native log and IDs before continuation')
    peak = tools = mcp = 0
    boundaries = set()
    seen = set()
    init = failed = False
    for path in paths:
        with Path(path).open(encoding='utf-8-sig') as stream:
            for number, line in enumerate(stream):
                if not line.endswith(chr(10)):
                    raise ValueError('incomplete Claude log')
                row = json.loads(line)
                if row.get('session_id') != parent:
                    continue
                kind = row.get('subtype')
                if kind == 'init':
                    names = row['tools']
                    if not isinstance(names, list):
                        raise ValueError('invalid Claude tool list')
                    init = True
                    tools = max(tools, len(names))
                    mcp = max(mcp, sum(name.startswith('mcp__') for name in names))
                elif kind == 'compact_boundary':
                    boundaries.add(row.get('uuid') or (str(path), number))
                    peak = max(peak, row['compact_metadata']['pre_tokens'])
                elif row.get('task_id') == agent:
                    seen.add(kind)
                    failed |= 'autocompact is thrashing' in str(row.get('summary','')).lower()
    if not init or 'task_started' not in seen:
        raise ValueError('missing matching Claude init or child')
    # Local stop thresholds, not vendor context limits.
    stop = failed or len(boundaries) >= 2 or (peak >= 500000 and tools >= 128)
    return dict(tools=tools, mcp=mcp, compactions=len(boundaries), peak=peak,
                thrashing=failed, decision='STOP' if stop else 'WARN' if tools>=128 or boundaries else 'OK')


if __name__ == '__main__':
    if sys.argv[1:] == ['--local-args']:
        print(json.dumps(local_args()))
        raise SystemExit(0)
    parser = argparse.ArgumentParser(description=__doc__,epilog='Use --local-args alone for offline Claude argument generation.')
    parser.add_argument('parent')
    parser.add_argument('agent')
    parser.add_argument('logs', nargs='+')
    args = parser.parse_args()
    report = inspect(args.logs, args.parent, args.agent)
    print(json.dumps(report))
    raise SystemExit(2 if report['decision']=='STOP' else 0)
