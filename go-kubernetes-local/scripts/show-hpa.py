import json, sys
from datetime import datetime, timezone
from pathlib import Path
rows=[json.loads(line) for line in (Path(sys.argv[1])/'hpa.jsonl').read_text().splitlines() if line.strip()]
print('Observed HPA changes during the 500 RPS Locust test (from hpa.jsonl)')
print('Time (UTC)              Ready   Desired')
last=None
for row in rows:
    value=(row.get('deployment',{}).get('availableReplicas',0),row.get('hpa',{}).get('desiredReplicas',0))
    if value!=last:
        stamp=datetime.fromtimestamp(row['timestamp'],timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        print(f'{stamp}     {value[0]:>2}       {value[1]:>2}')
        last=value
print('Maximum ready replicas:',max(r.get('deployment',{}).get('availableReplicas',0) for r in rows))
print('Health probes:',sum(r.get('http_status')==200 for r in rows),'successful of',len(rows))
