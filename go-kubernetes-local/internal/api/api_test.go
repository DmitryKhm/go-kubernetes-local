package api

import (
	"context"
	"errors"
	"local-stats/internal/stats"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

type memoryStore struct {
	mu   sync.Mutex
	h    []stats.Sample
	fail bool
}

func (m *memoryStore) Append(_ context.Context, _ string, s stats.Sample) ([]stats.Sample, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.fail {
		return nil, errors.New("offline")
	}
	old := append([]stats.Sample{}, m.h...)
	m.h = append(m.h, s)
	if len(m.h) > 50 {
		m.h = m.h[1:]
	}
	return old, nil
}
func (m *memoryStore) Analyze(_ context.Context, _ string, _ bool) (stats.Summary, bool, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return stats.Summarize(m.h), false, nil
}
func testHandler(t *testing.T, m *memoryStore) http.Handler {
	t.Helper()
	ctx, cancel := context.WithCancel(context.Background())
	s := New(ctx, m, 4, nil)
	t.Cleanup(func() { cancel(); s.Wait() })
	return s.Handler()
}
func TestValidationAndFailures(t *testing.T) {
	h := testHandler(t, &memoryStore{})
	for _, body := range []string{`{}`, `{"timestamp":"bad"}`, `{"timestamp":"2026-01-01T00:00:00Z","cpu":101}`, `{"timestamp":"2026-01-01T00:00:00Z","rps":-1}`, `{"timestamp":"2026-01-01T00:00:00Z","extra":1}`, `{"timestamp":"2026-01-01T00:00:00Z"} {}`} {
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("POST", "/ingest", strings.NewReader(body)))
		if w.Code != 400 {
			t.Fatalf("body %s: %d", body, w.Code)
		}
	}
	w := httptest.NewRecorder()
	h.ServeHTTP(w, httptest.NewRequest("GET", "/analyze", nil))
	if w.Code != 404 {
		t.Fatal(w.Code)
	}
	failing := testHandler(t, &memoryStore{fail: true})
	w = httptest.NewRecorder()
	failing.ServeHTTP(w, httptest.NewRequest("POST", "/ingest", strings.NewReader(`{"timestamp":"2026-01-01T00:00:00Z","cpu":10,"rps":100}`)))
	if w.Code != 503 {
		t.Fatal(w.Code)
	}
}
func TestConcurrentIngestion(t *testing.T) {
	m := &memoryStore{}
	h := testHandler(t, m)
	var wg sync.WaitGroup
	for i := 0; i < 100; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			w := httptest.NewRecorder()
			h.ServeHTTP(w, httptest.NewRequest("POST", "/ingest", strings.NewReader(`{"timestamp":"2026-01-01T00:00:00Z","cpu":50,"rps":500}`)))
			if w.Code != 200 {
				t.Errorf("status %d", w.Code)
			}
		}()
	}
	wg.Wait()
	if len(m.h) != 50 {
		t.Fatal(len(m.h))
	}
}
