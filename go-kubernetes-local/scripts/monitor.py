"""Record cluster state and active health probes during the actual load run."""
import json, sys, time, subprocess, urllib.request
from pathlib import Path

out=Path(sys.argv[1])
stop=out/'monitor.stop'
with (out/'hpa.jsonl').open('w',encoding='utf-8') as f:
    while not stop.exists():
        row={'timestamp':time.time()}
        for kind,name in [('hpa','stats-api'),('deployment','stats-api')]:
            try:
                raw=subprocess.check_output(['kubectl','get',kind,name,'-n','stats-lab','-o','json'],timeout=8)
                row[kind]=json.loads(raw).get('status',{})
            except Exception as e:
                row[kind+'_error']=str(e)
        start=time.monotonic()
        try:
            with urllib.request.urlopen('http://stats-lab-control-plane:30080/healthz',timeout=3) as r:
                row['http_status']=r.status
        except Exception as e:
            row['http_status']=0;row['probe_error']=str(e)
        row['probe_latency_ms']=(time.monotonic()-start)*1000
        f.write(json.dumps(row)+'\n');f.flush()
        time.sleep(5)
