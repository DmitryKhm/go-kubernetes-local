// Package stats implements one-step prediction without learning on the point
// being scored. All calculations use only the preceding (at most 50) events.
package stats

import "math"

const Window = 50
const MinHistory = 20
const Threshold = 2.0

type Sample struct {
	Timestamp string  `json:"timestamp"`
	CPU       float64 `json:"cpu"`
	RPS       float64 `json:"rps"`
}

type Summary struct {
	Count  int     `json:"count"`
	CPU    float64 `json:"predicted_cpu"`
	RPS    float64 `json:"predicted_rps"`
	CPUStd float64 `json:"cpu_stddev"`
	RPSStd float64 `json:"rps_stddev"`
}

type Score struct {
	Summary
	Ready      bool    `json:"ready"`
	CPUZ       float64 `json:"cpu_z"`
	RPSZ       float64 `json:"rps_z"`
	CPUAnomaly bool    `json:"cpu_anomaly"`
	RPSAnomaly bool    `json:"rps_anomaly"`
	Anomaly    bool    `json:"anomaly"`
}

// Summarize uses Welford's algorithm and population standard deviation.
// This avoids cancellation when the signal has a large mean and small spread.
func Summarize(history []Sample) Summary {
	if len(history) > Window {
		history = history[len(history)-Window:]
	}
	s := Summary{Count: len(history)}
	var cpuM2, rpsM2 float64
	for i, v := range history {
		n := float64(i + 1)
		dc, dr := v.CPU-s.CPU, v.RPS-s.RPS
		s.CPU += dc / n
		s.RPS += dr / n
		cpuM2 += dc * (v.CPU - s.CPU)
		rpsM2 += dr * (v.RPS - s.RPS)
	}
	if len(history) > 0 {
		s.CPUStd = math.Sqrt(math.Max(0, cpuM2/float64(len(history))))
		s.RPSStd = math.Sqrt(math.Max(0, rpsM2/float64(len(history))))
	}
	return s
}

func z(value, mean, sd float64) float64 {
	// Constant windows still detect a changed value; keep the result JSON-safe.
	return (value - mean) / math.Max(sd, 1e-9)
}

func Evaluate(history []Sample, current Sample) Score {
	s := Score{Summary: Summarize(history)}
	s.Ready = s.Count >= MinHistory
	if !s.Ready {
		return s
	}
	s.CPUZ = z(current.CPU, s.CPU, s.CPUStd)
	s.RPSZ = z(current.RPS, s.RPS, s.RPSStd)
	s.CPUAnomaly = math.Abs(s.CPUZ) > Threshold
	s.RPSAnomaly = math.Abs(s.RPSZ) > Threshold
	s.Anomaly = s.CPUAnomaly || s.RPSAnomaly
	return s
}
