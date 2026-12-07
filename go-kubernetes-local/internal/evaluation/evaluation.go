package evaluation

import (
	"local-stats/internal/stats"
	"math"
	"math/rand"
)

type Result struct {
	Seed            int64   `json:"seed"`
	Events          int     `json:"events"`
	NormalScored    int     `json:"normal_scored"`
	AnomaliesScored int     `json:"anomalies_scored"`
	Accuracy        float64 `json:"prediction_within_10pct_percent"`
	MAPE            float64 `json:"normal_rps_mape_percent"`
	FalsePositive   float64 `json:"false_positive_percent"`
	Recall          float64 `json:"anomaly_recall_percent"`
	Passed          bool    `json:"passed"`
}

// Run is a reproducible stationary synthetic experiment, not a claim about
// all workloads. RPS and CPU share a common latent load; spikes are labelled
// before prediction. Warmup is excluded, and anomalous events are not removed
// from history, matching the online service.
func Run(seed int64, n int) Result {
	rng := rand.New(rand.NewSource(seed))
	r := Result{Seed: seed, Events: n}
	h := make([]stats.Sample, 0, stats.Window)
	var correct, falsePositive, detected int
	var sumAPE float64
	for i := 0; i < n; i++ {
		noise := rng.NormFloat64()
		v := stats.Sample{CPU: 50 + 2*noise, RPS: 500 + 20*noise}
		label := i >= stats.Window && i%200 == 0
		if label {
			v.CPU = 95
			v.RPS = 1500
		}
		s := stats.Evaluate(h, v)
		if s.Ready {
			if label {
				r.AnomaliesScored++
				if s.Anomaly {
					detected++
				}
			} else {
				r.NormalScored++
				ape := math.Abs(s.RPS-v.RPS) / v.RPS
				sumAPE += ape
				if ape <= 0.10 {
					correct++
				}
				if s.Anomaly {
					falsePositive++
				}
			}
		}
		if len(h) == stats.Window {
			copy(h, h[1:])
			h = h[:len(h)-1]
		}
		h = append(h, v)
	}
	if r.NormalScored > 0 {
		r.Accuracy = 100 * float64(correct) / float64(r.NormalScored)
		r.MAPE = 100 * sumAPE / float64(r.NormalScored)
		r.FalsePositive = 100 * float64(falsePositive) / float64(r.NormalScored)
	}
	if r.AnomaliesScored > 0 {
		r.Recall = 100 * float64(detected) / float64(r.AnomaliesScored)
	}
	r.Passed = r.NormalScored > 0 && r.AnomaliesScored > 0 && r.Accuracy > 70 && r.FalsePositive < 10
	return r
}
