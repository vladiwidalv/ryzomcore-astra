#!/usr/bin/env python3
# Minimal client of the servdash MCP server: servdash_call.py list | <tool> <json arguments>
# Runs inside the ryzom container, e.g. servdash_call.py run_command {"dashboard":"mainland","process":"ais_fyros","command":"listBots","args":["*aegus*"]}
import json, subprocess, sys
p = subprocess.Popen(['bash', '/srv/ryzom/_servdash_mcp.sh'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
n = [0]
def rpc(method, params=None, notify=False):
    msg = {'jsonrpc': '2.0', 'method': method}
    if params is not None: msg['params'] = params
    if not notify:
        n[0] += 1; msg['id'] = n[0]
    p.stdin.write(json.dumps(msg) + '\n'); p.stdin.flush()
    if notify: return None
    while True:
        line = p.stdout.readline()
        if not line: return None
        r = json.loads(line)
        if r.get('id') == n[0]: return r
rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'cli', 'version': '1'}})
rpc('notifications/initialized', notify=True)
if sys.argv[1] == 'list':
    for t in rpc('tools/list')['result']['tools']:
        print(t['name'], '-', t.get('description', '')[:200]); print('   ', json.dumps(t.get('inputSchema', {}).get('properties', {}))[:400])
else:
    r = rpc('tools/call', {'name': sys.argv[1], 'arguments': json.loads(sys.argv[2])})
    for c in r.get('result', {}).get('content', []): print(c.get('text', ''))
    if 'error' in r: print(r['error'])
p.stdin.close(); p.terminate()
