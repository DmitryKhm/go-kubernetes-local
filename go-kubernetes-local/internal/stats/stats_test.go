package stats

import (
	"encoding/json"
	"math"
	"testing"
)

func TestWindowUsesLast50(t *testing.T) {
	h := make([]Sample, 60)
	for i := range h {
		h[i] = Sample{CPU: float64(i), RPS: float64(i * 10)}
	}
	s := Summarize(h)
	if s.Count != 50 || s.CPU != 34.5 || math.Abs(s.RPS-345) > 1e-9 {
		t.Fatalf("%+v", s)
	}
}

func TestNoLookaheadAndConstantWindow(t *testing.T) {
	h := make([]Sample, 50)
	for i := range h {
		h[i] = Sample{CPU: 10, RPS: 100}
	}
	s := Evaluate(h, Sample{CPU: 20, RPS: 200})
	if s.RPS != 100 || !s.Anomaly || !s.Ready {
		t.Fatalf("%+v", s)
	}
	if _, err := json.Marshal(s); err != nil {
		t.Fatal(err)
	}
	if Evaluate(h, Sample{CPU: 10, RPS: 100}).Anomaly {
		t.Fatal("constant value is normal")
	}
}

func TestWarmupAndStrictThreshold(t *testing.T) {
	if Evaluate(make([]Sample, 19), Sample{RPS: 100}).Ready {
		t.Fatal("warmup")
	}
	h := make([]Sample, 50)
	for i := range h {
		h[i].RPS = float64(i%2) * 2
	}
	if Evaluate(h, Sample{RPS: 3}).RPSAnomaly {
		t.Fatal("exactly 2 sigma is normal")
	}
	if !Evaluate(h, Sample{RPS: 3.001}).RPSAnomaly {
		t.Fatal("over 2 sigma")
	}
}
