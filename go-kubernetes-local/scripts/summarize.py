import csv, json, re, statistics, sys
from pathlib import Path
from datetime import datetime
from locust_result import read_result

out=Path(sys.argv[1])
def load(name,default=None):
    p=out/name
    return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else default
def ab(path):
    text=path.read_text(errors='replace')
    def num(pattern,default=None):
        m=re.search(pattern,text)
        return float(m.group(1)) if m else default
    n=num(r'Complete requests:\s+(\d+)',0)
    failed=num(r'Failed requests:\s+(\d+)',0)
    non2xx=num(r'Non-2xx responses:\s+(\d+)',0)
    rps=num(r'Requests per second:\s+([\d.]+)',0)
    # Non-2xx and transport failures may overlap; successful throughput is a
    # conservative lower bound. Keep both error counters visible separately.
    return {'requests':n,'failed':failed,'non_2xx':non2xx,'rps':rps,
      'successful_rps_lower_bound':rps*max(0,n-failed-non2xx)/n if n else 0,
      'mean_ms':num(r'Time per request:\s+([\d.]+)\s+\[ms\]\s+\(mean\)'),
      'p95_ms':num(r'95%\s+(\d+)')}

start=datetime.fromisoformat((out/'locust-start.txt').read_text().strip())
end=datetime.fromisoformat((out/'locust-end.txt').read_text().strip())
locust=read_result(out)
locust['duration_seconds']=(end-start).total_seconds()
series=[json.loads(line) for line in (out/'hpa.jsonl').read_text().splitlines() if line.strip()]
max_ready=max((r.get('deployment',{}).get('availableReplicas',0) for r in series),default=0)
max_desired=max((r.get('hpa',{}).get('desiredReplicas',0) for r in series),default=0)
start_ready=series[0].get('deployment',{}).get('availableReplicas',0) if series else 0
probe_success=100*sum(r.get('http_status')==200 for r in series)/max(len(series),1)
pairs=[]
for i in range(1,4):
    uncached=ab(out/f'cache-{i}-0.txt');cached=ab(out/f'cache-{i}-1.txt')
    gain=100*(uncached['mean_ms']-cached['mean_ms'])/uncached['mean_ms'] if uncached['mean_ms'] else None
    pairs.append({'pair':i,'without_cache':uncached,'with_cache':cached,'latency_reduction_percent':gain})
gain=statistics.median(p['latency_reduction_percent'] for p in pairs if p['latency_reduction_percent'] is not None)
cache_valid=all(p[k]['failed']==0 and p[k]['non_2xx']==0 for p in pairs for k in ['without_cache','with_cache'])
ab_gain=gain
confirmation=load('cache-confirmation.json')
cache_method='ApacheBench in runner container'
if confirmation:
    verified=confirmation['pairs']
    gain=statistics.median(p['latency_reduction_percent'] for p in verified)
    cache_valid=len(verified)==3 and all(p[k]['failed']==0 and p[k]['requests']==20000 for p in verified for k in ['without_cache','with_cache'])
    cache_valid=cache_valid and all(p['without_cache']['cache_headers'].get('bypass')==20000 and p['with_cache']['cache_headers'].get('hit')==20000 for p in verified)
    cache_method=confirmation['client']
throughput=ab(out/'ab.txt')
synthetic=load('synthetic.json',[])
alerts=load('alertmanager-alerts.json',[])
firing=any(a.get('labels',{}).get('alertname')=='TooManyAnomalies' and a.get('status',{}).get('state')=='active' for a in alerts)
host=load('host.json',{})
checks={
 'prediction_over_70_percent':bool(synthetic) and all(r['prediction_within_10pct_percent']>70 for r in synthetic),
 'false_positive_below_10_percent':bool(synthetic) and all(r['false_positive_percent']<10 for r in synthetic),
 'successful_throughput_at_least_1000_rps':throughput['successful_rps_lower_bound']>=1000,
 'five_minute_test':locust['duration_seconds']>=299,
 '500_rps_target_within_5_percent':475<=locust['rps']<=525,
 'p95_below_50_ms':locust['p95_ms']<50,
 'http_success_at_least_99_percent':locust['success_percent']>=99,
 'probe_availability_at_least_99_percent':probe_success>=99,
 'hpa_at_least_four_ready_replicas':start_ready==2 and max_ready>=4,
 'cache_reduction_at_least_20_percent':cache_valid and gain>=20,
 'alertmanager_received_alert':firing,
 'api_image_below_300_MB':0<host.get('api_image_bytes',0)<300_000_000,
 'at_least_10_screenshots':len(list((out/'screenshots').glob('*.png')))>=10}
summary={'run_id':out.name,'environment':host,'synthetic':synthetic,'locust':locust,
 'throughput':throughput,'hpa':{'start_ready':start_ready,'max_ready':max_ready,'max_desired':max_desired,'samples':len(series)},
 'probe_success_percent':probe_success,'cache_pairs':pairs,'cache_median_reduction_percent':gain,
 'cache_ab_median_reduction_percent':ab_gain,'cache_confirmation':confirmation,'cache_measurement_method':cache_method,
 'checks':checks,'all_measured_targets_passed':all(checks.values())}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
