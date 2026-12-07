FROM golang:1.26.3-bookworm AS build
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY cmd ./cmd
COPY internal ./internal
RUN mkdir -p /out && go mod tidy && go mod verify && \
    go test -race -v ./... 2>&1 | tee /out/unit-tests.txt
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/service ./cmd/service && \
    CGO_ENABLED=0 go build -trimpath -o /out/evaluate ./cmd/evaluate && \
    cp go.mod go.sum /out/ && /out/evaluate > /out/synthetic.json

FROM alpine:3.22 AS api
COPY --from=build /out/service /service
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/service"]

FROM golang:1.26.3-bookworm AS lab
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl jq apache2-utils python3-locust python3-reportlab \
    python3-pil python3-yaml python3-selenium chromium chromium-driver \
    xvfb xterm x11-apps xdotool imagemagick fonts-dejavu-core git \
    && rm -rf /var/lib/apt/lists/*
ARG KUBECTL_VERSION=v1.34.0
ARG HELM_VERSION=v3.18.6
RUN arch=$(dpkg --print-architecture) && \
    curl --fail --retry 4 -L "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${arch}/kubectl" -o /usr/local/bin/kubectl && \
    curl --fail --retry 4 -L "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${arch}/kubectl.sha256" -o /tmp/kubectl.sha256 && \
    printf '%s  /usr/local/bin/kubectl\n' "$(cat /tmp/kubectl.sha256)" | sha256sum -c - && \
    curl --fail --retry 4 -L "https://get.helm.sh/helm-${HELM_VERSION}-linux-${arch}.tar.gz" -o /tmp/helm.tar.gz && \
    curl --fail --retry 4 -L "https://get.helm.sh/helm-${HELM_VERSION}-linux-${arch}.tar.gz.sha256sum" -o /tmp/helm.sha256 && \
    printf '%s  /tmp/helm.tar.gz\n' "$(cut -d' ' -f1 /tmp/helm.sha256)" | sha256sum -c - && \
    tar -xzf /tmp/helm.tar.gz -C /tmp && mv /tmp/linux-${arch}/helm /usr/local/bin/helm && \
    chmod +x /usr/local/bin/kubectl && rm -rf /tmp/helm* /tmp/linux-*
COPY --from=build /out /opt/build
COPY --from=build /go/pkg/mod /go/pkg/mod
WORKDIR /project
ENV KUBECONFIG=/project/.tools/container.kubeconfig
ENTRYPOINT ["bash", "/project/scripts/run.sh"]
