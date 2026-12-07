import csv, sys
from pathlib import Path
from locust_result import read_result
out=Path(sys.argv[1])
r=read_result(out)
print('Locust: final terminal results (target 500 RPS, duration 300 seconds)')
for key in ['requests','failures','rps','p95_ms','p99_ms','csv_snapshot_requests']:
    print(f'{key:25s}: {r[key]}')
print(f'HTTP success percent     : {r["success_percent"]:.3f}%')
print('\nRecorded errors:')
print((out/'locust_failures.csv').read_text(encoding='utf-8-sig'))
