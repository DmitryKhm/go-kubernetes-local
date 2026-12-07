"""Read final terminal counters; keep the periodic CSV snapshot separately."""
import csv, re

def read_result(out):
    rows=list(csv.DictReader((out/'locust_stats.csv').open(encoding='utf-8-sig')))
    csv_row=next(r for r in rows if r.get('Name')=='Aggregated')
    text=(out/'locust.txt').read_text(encoding='utf-8-sig')
    pattern=r'^\s*Aggregated\s+(\d+)\s+(\d+)\([^)]*\)\s*\|\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\|\s*([\d.]+)\s+([\d.]+)\s*$'
    matches=list(re.finditer(pattern,text,re.MULTILINE))
    if not matches:
        raise ValueError('Missing final Locust aggregate row')
    m=matches[-1]
    percentile_rows=[]
    for line in text.splitlines():
        fields=line.split()
        if fields and fields[0]=='Aggregated' and len(fields)==13 and all(x.isdigit() for x in fields[1:]):
            percentile_rows.append([int(x) for x in fields[1:]])
    if not percentile_rows:
        raise ValueError('Missing final Locust percentiles')
    p=percentile_rows[-1]
    requests=int(m[1]);failures=int(m[2])
    if p[-1]!=requests:
        raise ValueError('Final Locust tables disagree on request count')
    return {'requests':requests,'failures':failures,'rps':float(m[7]),
      'mean_ms':float(m[3]),'p95_ms':p[5],'p99_ms':p[7],
      'success_percent':100*(requests-failures)/max(requests,1),
      'source':'final terminal tables in locust.txt',
      'csv_snapshot_requests':int(csv_row['Request Count']),
      'csv_snapshot_mean_ms':float(csv_row['Average Response Time'])}
