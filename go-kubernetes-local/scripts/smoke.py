import json, sys, urllib.request, urllib.error
from datetime import datetime, timezone

base='http://stats-lab-control-plane:30080'
def post(cpu,rps,stream='smoke'):
    body=json.dumps({'stream':stream,'timestamp':datetime.now(timezone.utc).isoformat(),'cpu':cpu,'rps':rps}).encode()
    with urllib.request.urlopen(urllib.request.Request(base+'/ingest',body,{'Content-Type':'application/json'}),timeout=5) as r:
        return json.load(r)

for i in range(50): post(50+(i%2),500+(i%2)*10)
normal=post(50.5,505)
spike=post(95,1500)
assert normal['ready'] and not normal['anomaly'], normal
assert spike['anomaly'] and spike['count']==50,spike
for i in range(50): post(50+(i%2),500+(i%2)*10,'cache')
with urllib.request.urlopen(base+'/analyze?stream=cache') as r: initial=json.load(r)
with urllib.request.urlopen(base+'/analyze?stream=cache') as r:
    assert r.headers.get('X-Cache')=='hit'
    assert initial==json.load(r)
print(json.dumps({'normal':normal,'spike':spike,'cache_window':initial,'cache_hit_verified':True},indent=2))
