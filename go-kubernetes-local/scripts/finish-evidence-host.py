"""Collect remaining evidence from the running local cluster; no Docker calls."""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
kube=str(root/'.tools/host.kubeconfig')
kubectl=os.environ.get('KUBECTL_PATH',r'C:\Program Files\Docker\Docker\resources\bin\kubectl.exe')
def command(name,args):
    p=subprocess.run([kubectl,'--kubeconfig',kube,'--request-timeout=10s',*args],capture_output=True,check=True)
    (out/name).write_bytes(p.stdout)
def fetch(name,url):
    with urllib.request.urlopen(url,timeout=10) as r:data=r.read()
    (out/name).write_bytes(data)
    return data
env=dict(os.environ,LAB_BASE_URL='http://localhost:18080')
with (out/'alert-injection.txt').open('w',encoding='utf-8') as f:
    subprocess.run([sys.executable,str(root/'scripts/alerts.py')],env=env,stdout=f,check=True)
for attempt in range(10):
    time.sleep(5)
    alerts=json.loads(fetch('alertmanager-alerts.json','http://localhost:19093/api/v2/alerts'))
    if any(a.get('labels',{}).get('alertname')=='TooManyAnomalies' and a.get('status',{}).get('state')=='active' for a in alerts):break
else:raise RuntimeError('Expected Alertmanager alert did not become active')
fetch('prometheus-alerts.json','http://localhost:19090/api/v1/alerts')
fetch('prometheus-targets.json','http://localhost:19090/api/v1/targets')
fetch('sample-pod-metrics.txt','http://localhost:18080/metrics')
command('service.log',['logs','-n','stats-lab','-l','app=stats-api','--all-containers=true','--prefix','--tail=500'])
command('events.txt',['get','events','-n','stats-lab','--sort-by=.lastTimestamp'])
command('cluster-final.txt',['get','pods,hpa','-n','stats-lab'])
(out/'completed.txt').write_text(datetime.now(timezone.utc).isoformat()+'\n',encoding='utf-8')
print('Alertmanager active alert confirmed; logs, targets and metrics saved.')
