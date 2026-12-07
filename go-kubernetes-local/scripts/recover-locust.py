"""Recover completion metadata from the actual Locust log, without rerunning it."""
import csv, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

out=Path(sys.argv[1])
text=(out/'locust.txt').read_text(encoding='utf-8-sig')
stamp=r'\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})\]'
ended=re.search(stamp+r'.*Shutting down \(exit code (\d+)\)',text)
if not ended or '--run-time limit reached' not in text:
    raise SystemExit('Locust did not finish its timed run; refusing to invent completion metadata.')
rows=list(csv.DictReader((out/'locust_stats.csv').open(encoding='utf-8-sig')))
row=next(r for r in rows if r.get('Name')=='Aggregated')
if int(row['Request Count'])<=0:
    raise SystemExit('No recorded requests.')
end=datetime.strptime(ended.group(1),'%Y-%m-%d %H:%M:%S,%f').replace(tzinfo=timezone.utc)
start=datetime.fromisoformat((out/'locust-start.txt').read_text().strip())
if '--range' in sys.argv:
    print('from='+str(int(start.timestamp()*1000)-15000)+'&to='+str(int(end.timestamp()*1000)+15000))
else:
    if not (out/'locust-end.txt').exists():
        (out/'locust-end.txt').write_text(end.isoformat()+'\n',encoding='utf-8')
    if not (out/'locust.exit').exists():
        (out/'locust.exit').write_text(ended.group(2)+'\n',encoding='utf-8')
    print('Reusing completed Locust run:',row['Request Count'],'requests;',row['Failure Count'],'failures.')

