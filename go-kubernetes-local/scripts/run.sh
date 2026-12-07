#!/usr/bin/env bash
set -euo pipefail
cd /project
mode=${1:-all}
run_id=${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}
out="/project/results/$run_id"
mkdir -p "$out/screenshots" "$out/manifests" /project/reports
export RESULT_DIR="$out"
exec > >(tee -a "$out/session.log") 2>&1
trap 'rc=$?; echo "Run failed at line $LINENO, exit $rc"; kubectl get pods -A || true; kubectl get events -n stats-lab --sort-by=.lastTimestamp | tail -25 || true; exit $rc' ERR
cp /opt/build/{unit-tests.txt,synthetic.json,go.mod,go.sum} "$out/"
# Keep the resolved dependency lockfile alongside the source for reproduction.
cp /opt/build/{go.mod,go.sum} /project/
if [[ -f results/host.json ]]; then cp results/host.json "$out/host.json"; fi
if [[ -f verification/setup-errors.json ]]; then cp verification/setup-errors.json "$out/run-errors.json"; fi
if [[ "$mode" == finish ]]; then
  date -u --iso-8601=seconds > "$out/resumed.txt"
else
  date -u --iso-8601=seconds > "$out/started.txt"
fi
if [[ "$mode" != collect && "$mode" != finish ]]; then bash scripts/deploy.sh; fi
if [[ "$mode" == deploy ]]; then exit 0; fi

Xvfb :98 -screen 0 1800x1000x24 -nolisten tcp -noreset &
xvfb_pid=$!
trap 'kill "$xvfb_pid" 2>/dev/null || true' EXIT
export DISPLAY=:98
sleep 1
cap() { bash scripts/capture.sh "$out/screenshots/$1.png" "${@:2}"; }
base=http://stats-lab-control-plane:30080
prom=http://stats-lab-control-plane:30090
grafana=http://stats-lab-control-plane:30300

if [[ "$mode" != finish ]]; then
kubectl version -o json > "$out/kubernetes-version.json"
kubectl get nodes -o wide > "$out/nodes.txt"
kubectl get pods,hpa,ingress -n stats-lab -o wide > "$out/cluster-before.txt"
kubectl get deployment,service,ingress,hpa,configmap -n stats-lab -o yaml > "$out/manifests/deployed.yaml"
helm list -n stats-lab > "$out/helm.txt"
cap 01-nodes kubectl get nodes -o wide
cap 02-pods kubectl get pods -n stats-lab -o wide
cap 03-ingress kubectl get ingress,service -n stats-lab
cap 04-unit-tests tail -26 "$out/unit-tests.txt"
/opt/build/evaluate > "$out/synthetic.json"
cap 05-synthetic jq '.[] | {seed, prediction_within_10pct_percent, false_positive_percent, anomaly_recall_percent, passed}' "$out/synthetic.json"
python3 scripts/smoke.py > "$out/smoke.json"
cap 06-ingest jq '{normal: {ready: .normal.ready, predicted_rps: .normal.predicted_rps, anomaly: .normal.anomaly}, spike: {rps_z: .spike.rps_z, anomaly: .spike.anomaly}, cache_hit_verified}' "$out/smoke.json"

# Real Redis integration tests, with dependencies already cached in this image.
kubectl port-forward -n stats-lab deployment/redis 16379:6379 > "$out/redis-forward.log" 2>&1 &
redis_forward=$!
sleep 2
REDIS_TEST_ADDR=127.0.0.1:16379 go test -race -v ./internal/store | tee "$out/redis-tests.txt"
kill "$redis_forward" 2>/dev/null || true

# A repeat run may inherit five pods from the previous test. Wait for HPA to
# return naturally to two; do not manually manufacture a scaling result.
for attempt in {1..72}; do
  ready=$(kubectl get deployment stats-api -n stats-lab -o jsonpath='{.status.availableReplicas}')
  desired=$(kubectl get hpa stats-api -n stats-lab -o jsonpath='{.status.desiredReplicas}')
  [[ "$ready" == 2 && "$desired" == 2 ]] && break
  echo "Waiting for HPA idle baseline: ready=$ready desired=$desired"
  sleep 5
done
python3 scripts/monitor.py "$out" &
monitor_pid=$!
sleep 1
date -u --iso-8601=seconds > "$out/locust-start.txt"
if locust -f load/locustfile.py --headless -u 200 -r 200 -t 300s --host "$base" \
  --csv "$out/locust" --csv-full-history --only-summary > "$out/locust.txt" 2>&1; then
  locust_rc=0
else
  locust_rc=$?
fi
echo "$locust_rc" > "$out/locust.exit"
date -u --iso-8601=seconds > "$out/locust-end.txt"
touch "$out/monitor.stop"
wait "$monitor_pid"
else
python3 scripts/recover-locust.py "$out"
fi
cap 07-locust python3 scripts/show-locust.py "$out"
kubectl get hpa -n stats-lab -o yaml > "$out/hpa-after.yaml"
kubectl top pods -n stats-lab > "$out/top-pods.txt"
cap 08-hpa python3 scripts/show-hpa.py "$out"
cap 09-top kubectl top pods -n stats-lab
dashboard_range=$(python3 scripts/recover-locust.py "$out" --range)
python3 scripts/browser_capture.py "$grafana/d/traffic?orgId=1&kiosk&$dashboard_range" "$out/screenshots/10-traffic.png"
python3 scripts/browser_capture.py "$grafana/d/scaling?orgId=1&kiosk&$dashboard_range" "$out/screenshots/11-scaling.png"

# 60-second throughput test; variable-sized JSON responses require -l.
printf '%s\n' '{"stream":"ab","timestamp":"2026-12-07T00:00:00Z","cpu":50,"rps":500}' > "$out/payload.json"
if ab -r -l -k -c 100 -t 60 -n 10000000 -p "$out/payload.json" -T application/json "$base/ingest" > "$out/ab.txt" 2>&1; then
  ab_rc=0
else
  ab_rc=$?
fi
echo "$ab_rc" > "$out/ab.exit"
cap 12-throughput tail -28 "$out/ab.txt"

# Paired cache experiment: same read-only window, same endpoint and concurrency.
# Alternate order across three pairs to reduce warmup and time-order bias.
curl --fail -s "$base/analyze?stream=cache" >/dev/null
for pair in 1 2 3; do
  if (( pair % 2 )); then order='0 1'; else order='1 0'; fi
  for cache in $order; do
    if ab -r -l -k -c 25 -n 20000 "$base/analyze?stream=cache&cache=$cache" > "$out/cache-${pair}-${cache}.txt" 2>&1; then
      echo 0 > "$out/cache-${pair}-${cache}.exit"
    else
      echo "$?" > "$out/cache-${pair}-${cache}.exit"
    fi
  done
done

pod=$(kubectl get pod -n stats-lab -l app=stats-api -o jsonpath='{.items[0].metadata.name}')
kubectl port-forward -n stats-lab "pod/$pod" 16060:6060 > "$out/pprof-forward.log" 2>&1 &
pprof_forward=$!
sleep 2
ab -r -l -k -c 50 -t 20 -n 10000000 -p "$out/payload.json" -T application/json "$base/ingest" > "$out/profile-load.txt" 2>&1 &
profile_load=$!
curl --fail -s 'http://127.0.0.1:16060/debug/pprof/profile?seconds=15' -o "$out/cpu.pprof"
if wait "$profile_load"; then echo 0 > "$out/profile-load.exit"; else echo "$?" > "$out/profile-load.exit"; fi
kill "$pprof_forward" 2>/dev/null || true
go tool pprof -top /opt/build/service "$out/cpu.pprof" > "$out/pprof-top.txt"
cap 13-pprof head -27 "$out/pprof-top.txt"
kubectl exec -n stats-lab deployment/redis -- redis-cli CONFIG GET maxmemory maxmemory-policy > "$out/redis-config.txt"
kubectl exec -n stats-lab deployment/redis -- redis-cli INFO memory >> "$out/redis-config.txt"
cap 14-redis head -25 "$out/redis-config.txt"
python3 scripts/alerts.py > "$out/alert-injection.txt"
sleep 20
curl --fail -s "$prom/api/v1/alerts" > "$out/prometheus-alerts.json"
curl --fail -s 'http://stats-lab-control-plane:30093/api/v2/alerts' > "$out/alertmanager-alerts.json"
cap 15-alerts jq '.[] | {labels, startsAt, status}' "$out/alertmanager-alerts.json"
python3 scripts/browser_capture.py "$grafana/d/analytics?orgId=1&kiosk" "$out/screenshots/16-analytics.png"
curl --fail -s "$prom/api/v1/targets" > "$out/prometheus-targets.json"
curl --fail -s "$base/metrics" > "$out/sample-pod-metrics.txt"
kubectl logs -n stats-lab -l app=stats-api --all-containers=true --prefix --tail=500 > "$out/service.log"
kubectl get events -n stats-lab --sort-by=.lastTimestamp > "$out/events.txt"
date -u --iso-8601=seconds > "$out/completed.txt"
python3 scripts/summarize.py "$out"
python3 report/build.py "$out" /project/reports
printf '%s\n' "$run_id" > /project/results/latest.txt
python3 scripts/package.py "$out"
echo "Reports: /project/reports. Evidence: $out"
cat "$out/summary.json"
