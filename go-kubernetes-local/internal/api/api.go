package api

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"regexp"
	"strconv"
	"sync"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"
	"local-stats/internal/stats"
	"local-stats/internal/store"
)

type Storage interface {
	Append(context.Context, string, stats.Sample) ([]stats.Sample, error)
	Analyze(context.Context, string, bool) (stats.Summary, bool, error)
}

type request struct {
	Stream    string   `json:"stream"`
	Timestamp string   `json:"timestamp"`
	CPU       *float64 `json:"cpu"`
	RPS       *float64 `json:"rps"`
}
type outcome struct {
	score stats.Score
	err   error
}
type work struct {
	ctx    context.Context
	stream string
	sample stats.Sample
	result chan outcome
}

type Server struct {
	storage   Storage
	queue     chan work
	wg        sync.WaitGroup
	requests  *prometheus.CounterVec
	latency   *prometheus.HistogramVec
	events    prometheus.Counter
	anomalies prometheus.Counter
	cache     *prometheus.CounterVec
	registry  *prometheus.Registry
	ready     func(context.Context) error
}

var streamPattern = regexp.MustCompile(`^[a-zA-Z0-9_-]{1,32}$`)

func New(ctx context.Context, storage Storage, workers int, ready func(context.Context) error) *Server {
	reg := prometheus.NewRegistry()
	s := &Server{storage: storage, queue: make(chan work, 256), registry: reg, ready: ready}
	s.requests = prometheus.NewCounterVec(prometheus.CounterOpts{Name: "stats_http_requests_total", Help: "Completed HTTP requests."}, []string{"route", "status"})
	s.latency = prometheus.NewHistogramVec(prometheus.HistogramOpts{Name: "stats_http_duration_seconds", Help: "Server latency including queue and Redis.", Buckets: []float64{.0005, .001, .002, .005, .01, .025, .05, .1, .25, .5, 1, 2}}, []string{"route"})
	s.events = prometheus.NewCounter(prometheus.CounterOpts{Name: "stats_events_total", Help: "Accepted events."})
	s.anomalies = prometheus.NewCounter(prometheus.CounterOpts{Name: "stats_anomalies_total", Help: "Events anomalous in CPU or RPS."})
	s.cache = prometheus.NewCounterVec(prometheus.CounterOpts{Name: "stats_cache_total", Help: "Analysis cache outcomes."}, []string{"result"})
	reg.MustRegister(s.requests, s.latency, s.events, s.anomalies, s.cache, prometheus.NewGoCollector(), prometheus.NewProcessCollector(prometheus.ProcessCollectorOpts{}))
	reg.MustRegister(prometheus.NewGaugeFunc(prometheus.GaugeOpts{Name: "stats_queue_depth", Help: "Queued events."}, func() float64 { return float64(len(s.queue)) }))
	if workers < 1 {
		workers = 1
	}
	for i := 0; i < workers; i++ {
		s.wg.Add(1)
		go s.worker(ctx)
	}
	return s
}

func (s *Server) worker(ctx context.Context) {
	defer s.wg.Done()
	for {
		select {
		case <-ctx.Done():
			return
		case job := <-s.queue:
			if job.ctx.Err() != nil {
				job.result <- outcome{err: job.ctx.Err()}
				continue
			}
			h, err := s.storage.Append(job.ctx, job.stream, job.sample)
			res := outcome{err: err}
			if err == nil {
				res.score = stats.Evaluate(h, job.sample)
				s.events.Inc()
				if res.score.Anomaly {
					s.anomalies.Inc()
				}
			}
			job.result <- res
		}
	}
}

func (s *Server) Wait() { s.wg.Wait() }

func writeJSON(w http.ResponseWriter, status int, v interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func failure(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}

type responseWriter struct {
	http.ResponseWriter
	status int
}

func (w *responseWriter) WriteHeader(status int) {
	w.status = status
	w.ResponseWriter.WriteHeader(status)
}

func (s *Server) instrument(route string, next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rw := &responseWriter{ResponseWriter: w, status: 200}
		next(rw, r)
		s.requests.WithLabelValues(route, strconv.Itoa(rw.status)).Inc()
		s.latency.WithLabelValues(route).Observe(time.Since(start).Seconds())
	}
}

func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("POST /ingest", s.instrument("/ingest", s.ingest))
	mux.HandleFunc("GET /analyze", s.instrument("/analyze", s.analyze))
	mux.Handle("GET /metrics", promhttp.HandlerFor(s.registry, promhttp.HandlerOpts{}))
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) { writeJSON(w, 200, map[string]string{"status": "alive"}) })
	mux.HandleFunc("GET /readyz", func(w http.ResponseWriter, r *http.Request) {
		ctx, cancel := context.WithTimeout(r.Context(), 500*time.Millisecond)
		defer cancel()
		if s.ready != nil && s.ready(ctx) != nil {
			failure(w, 503, "Redis unavailable")
			return
		}
		writeJSON(w, 200, map[string]string{"status": "ready"})
	})
	return mux
}

func (s *Server) ingest(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	var payload request
	if err := dec.Decode(&payload); err != nil {
		failure(w, 400, "invalid JSON or body larger than 4096 bytes")
		return
	}
	if dec.Decode(&struct{}{}) != io.EOF {
		failure(w, 400, "exactly one JSON object is required")
		return
	}
	if payload.Stream == "" {
		payload.Stream = "iot"
	}
	if !streamPattern.MatchString(payload.Stream) {
		failure(w, 400, "invalid stream name")
		return
	}
	if _, err := time.Parse(time.RFC3339Nano, payload.Timestamp); err != nil {
		failure(w, 400, "timestamp must be RFC3339")
		return
	}
	if payload.CPU == nil || payload.RPS == nil {
		failure(w, 400, "cpu and rps are required")
		return
	}
	cpu, rps := *payload.CPU, *payload.RPS
	if math.IsNaN(cpu) || math.IsNaN(rps) || math.IsInf(cpu, 0) || math.IsInf(rps, 0) || cpu < 0 || cpu > 100 || rps < 0 || rps > 1e9 {
		failure(w, 400, "cpu must be 0..100; rps must be 0..1e9")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
	defer cancel()
	job := work{ctx: ctx, stream: payload.Stream, sample: stats.Sample{Timestamp: payload.Timestamp, CPU: cpu, RPS: rps}, result: make(chan outcome, 1)}
	select {
	case s.queue <- job:
	default:
		failure(w, 503, "worker queue full")
		return
	}
	select {
	case <-ctx.Done():
		failure(w, 504, "processing deadline exceeded")
	case res := <-job.result:
		if res.err != nil {
			if errors.Is(res.err, store.ErrFull) {
				failure(w, 429, "stream limit reached")
				return
			}
			failure(w, 503, "storage unavailable")
			return
		}
		writeJSON(w, 200, res.score)
	}
}

func (s *Server) analyze(w http.ResponseWriter, r *http.Request) {
	stream := r.URL.Query().Get("stream")
	if stream == "" {
		stream = "iot"
	}
	if !streamPattern.MatchString(stream) {
		failure(w, 400, "invalid stream name")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
	defer cancel()
	cache := r.URL.Query().Get("cache") != "0"
	result, hit, err := s.storage.Analyze(ctx, stream, cache)
	if err != nil {
		failure(w, 503, "storage unavailable")
		return
	}
	if result.Count == 0 {
		failure(w, 404, "stream has no events")
		return
	}
	label := "miss"
	if hit {
		label = "hit"
	}
	if !cache {
		label = "bypass"
	}
	s.cache.WithLabelValues(label).Inc()
	w.Header().Set("X-Cache", label)
	writeJSON(w, 200, result)
}
