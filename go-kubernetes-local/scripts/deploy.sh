#!/usr/bin/env bash
set -euo pipefail
cd /project
test "$(kubectl config current-context)" = 'kind-stats-lab'
kubectl apply -f k8s/app.yaml
helm upgrade --install redis charts/redis --namespace stats-lab --wait --timeout 5m
kubectl rollout status deployment/stats-api -n stats-lab --timeout=300s

curl --fail --retry 4 -L https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.8.1/components.yaml -o .tools/metrics-server.yaml
kubectl apply -f .tools/metrics-server.yaml
# Kind uses self-signed kubelet certificates. This flag is confined to this lab.
kubectl patch deployment metrics-server -n kube-system --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl rollout status deployment/metrics-server -n kube-system --timeout=300s

helm repo add nginx-stable https://helm.nginx.com/stable --force-update
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
helm repo update
helm upgrade --install ingress nginx-stable/nginx-ingress --version 2.3.1 \
  --namespace stats-lab -f k8s/nginx-values.yaml --skip-crds --wait --timeout 8m
helm upgrade --install monitor prometheus-community/prometheus --version 27.20.0 \
  --namespace stats-lab -f k8s/prometheus-values.yaml --wait --timeout 10m
python3 scripts/dashboards.py
kubectl create configmap grafana-dashboards --namespace stats-lab --from-file=monitoring/ \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/grafana.yaml
kubectl rollout status deployment/grafana -n stats-lab --timeout=300s
kubectl wait --for=condition=available apiservice/v1beta1.metrics.k8s.io --timeout=180s
curl --retry 20 --retry-delay 2 --retry-connrefused --fail http://stats-lab-control-plane:30080/healthz
kubectl get pods,hpa,ingress -n stats-lab
