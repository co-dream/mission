"""Offline drift check for a local app-server v2 export. No CLI or provider calls."""
import json
import sys
from pathlib import Path

def check(path):
    definitions=json.loads(Path(path).read_bytes())['definitions']
    for name,expected in {
        'CollabAgentStatus':'pendingInit running interrupted completed errored shutdown notFound',
        'CollabAgentToolCallStatus':'inProgress completed failed interrupted',
        'CollabAgentTool':'spawnAgent sendInput resumeAgent wait closeAgent sendMessage followupTask interruptAgent listAgents'
    }.items():
        if set(definitions[name]['enum'])!=set(expected.split()):
            raise ValueError(name+' changed, review native evidence before enabling replacement')
    state=definitions['CollabAgentState']
    if state['properties']['status']['$ref']!='#/definitions/CollabAgentStatus' or 'status' not in state['required']:
        raise ValueError('agent status binding changed')
    item,=[v for v in definitions['ThreadItem']['oneOf'] if v.get('title')=='CollabAgentToolCallThreadItem']
    if set(item['required'])!=set('agentsStates id receiverThreadIds senderThreadId status tool type'.split()):
        raise ValueError('dispatch identity fields changed')
    if item['properties']['agentsStates']['additionalProperties']['$ref']!='#/definitions/CollabAgentState':
        raise ValueError('child state envelope changed')

if __name__=='__main__':
    check(sys.argv[1])
    print('Known Codex 0.177.4 app-server shape only. No proof of shutdown.')
