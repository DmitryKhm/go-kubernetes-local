import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def dashboard(uid, title, metrics):
    panels=[]
    for i,(name,expr,unit) in enumerate(metrics):
        panels.append({'id':i+1,'title':name,'type':'timeseries',
          'datasource':{'type':'prometheus','uid':'prometheus'},
          'gridPos':{'x':(i%2)*12,'y':(i//2)*9,'w':12,'h':9},
          'fieldConfig':{'defaults':{'unit':unit},'overrides':[]},
          'targets':[{'refId':'A','expr':expr,'legendFormat':'{{pod}}{{result}}'}],
          'options':{'legend':{'displayMode':'list','placement':'bottom'}}})
    return {'uid':uid,'title':title,'schemaVersion':39,'version':1,'timezone':'browser',
            'refresh':'5s','time':{'from':'now-15m','to':'now'},'panels':panels}

configs=[('traffic','HTTP: throughput and latency',[
    ('Successful RPS','sum(rate(stats_http_requests_total{status="200"}[30s]))','reqps'),
    ('Ingest latency p95 (server)','histogram_quantile(0.95,sum by(le)(rate(stats_http_duration_seconds_bucket{route="/ingest"}[30s])))','s'),
    ('HTTP failures/sec','sum(rate(stats_http_requests_total{status!="200"}[30s])) or vector(0)','reqps'),
    ('Average server latency','sum(rate(stats_http_duration_seconds_sum[30s])) / clamp_min(sum(rate(stats_http_duration_seconds_count[30s])),1)','s')]),
 ('analytics','Analytics: anomalies and cache',[
    ('Anomalies per minute','sum(increase(stats_anomalies_total[1m]))','short'),
    ('Anomaly fraction','sum(rate(stats_anomalies_total[1m])) / clamp_min(sum(rate(stats_events_total[1m])),1)','percentunit'),
    ('Cache outcomes/sec','sum by(result)(rate(stats_cache_total[30s]))','ops'),
    ('Queue depth','stats_queue_depth','short')]),
 ('scaling','Kubernetes: replicas and CPU',[
    ('Ready replicas','kube_deployment_status_replicas_available{namespace="stats-lab",deployment="stats-api"}','short'),
    ('Desired replicas','kube_horizontalpodautoscaler_status_desired_replicas{namespace="stats-lab",horizontalpodautoscaler="stats-api"}','short'),
    ('API CPU cores by pod','rate(process_cpu_seconds_total{job="stats-api"}[30s])','cores'),
    ('API memory by pod','process_resident_memory_bytes{job="stats-api"}','bytes')])]

folder=ROOT/'monitoring';folder.mkdir(exist_ok=True)
for uid,title,metrics in configs:
    (folder/(uid+'.json')).write_text(json.dumps(dashboard(uid,title,metrics),indent=2),encoding='utf-8')
