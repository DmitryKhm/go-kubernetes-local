import json, time, urllib.request, os
from datetime import datetime,timezone
url=os.environ.get('LAB_BASE_URL','http://stats-lab-control-plane:30080')+'/ingest'
for i in range(600):
    spike=(i%60==59)
    data={'stream':'alerts','timestamp':datetime.now(timezone.utc).isoformat(),
          'cpu':95 if spike else 50+(i%2), 'rps':1500 if spike else 500+(i%2)*10}
    with urllib.request.urlopen(urllib.request.Request(url,json.dumps(data).encode(),{'Content-Type':'application/json'}),timeout=5) as r:
        r.read()
    time.sleep(.025)
print('Sent 600 events including 10 labelled spikes to stream alerts.')
