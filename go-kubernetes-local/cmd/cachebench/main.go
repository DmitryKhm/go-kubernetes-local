// Cachebench compares real HTTP latency against the same immutable window.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"sort"
	"sync"
	"sync/atomic"
	"time"
)

type Measurement struct {
	Requests     int            `json:"requests"`
	Failed       int64          `json:"failed"`
	MeanMS       float64        `json:"mean_ms"`
	P95MS        float64        `json:"p95_ms"`
	RPS          float64        `json:"rps"`
	CacheHeaders map[string]int `json:"cache_headers"`
}
type Pair struct {
	Pair    int         `json:"pair"`
	Without Measurement `json:"without_cache"`
	With    Measurement `json:"with_cache"`
	Gain    float64     `json:"latency_reduction_percent"`
}

func measure(client *http.Client, url string, n, concurrency int) Measurement {
	times := make([]float64, n)
	headers := make([]string, n)
	var next atomic.Int64
	var failed atomic.Int64
	var wg sync.WaitGroup
	start := time.Now()
	for w := 0; w < concurrency; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for {
				i := int(next.Add(1) - 1)
				if i >= n {
					return
				}
				t := time.Now()
				r, err := client.Get(url)
				if err != nil {
					failed.Add(1)
				} else {
					body, readerr := io.ReadAll(r.Body)
					r.Body.Close()
					var result struct {
						Count int `json:"count"`
					}
					if readerr != nil || r.StatusCode != 200 || json.Unmarshal(body, &result) != nil || result.Count != 50 {
						failed.Add(1)
					}
					headers[i] = r.Header.Get("X-Cache")
				}
				times[i] = float64(time.Since(t)) / float64(time.Millisecond)
			}
		}()
	}
	wg.Wait()
	elapsed := time.Since(start).Seconds()
	m := Measurement{Requests: n, Failed: failed.Load(), RPS: float64(n) / elapsed, CacheHeaders: map[string]int{}}
	for i, v := range times {
		m.MeanMS += v
		m.CacheHeaders[headers[i]]++
	}
	m.MeanMS /= float64(n)
	sort.Float64s(times)
	m.P95MS = times[(n*95-1)/100]
	return m
}
func main() {
	base := flag.String("base", "http://localhost:18080", "service origin")
	output := flag.String("out", "cache-confirmation.json", "result JSON")
	n := flag.Int("n", 20000, "requests per series")
	c := flag.Int("c", 25, "concurrency")
	flag.Parse()
	if *n < 100 || *c < 1 {
		panic("n>=100 and c>=1 required")
	}
	transport := &http.Transport{MaxIdleConns: 100, MaxIdleConnsPerHost: *c, MaxConnsPerHost: *c, IdleConnTimeout: 90 * time.Second}
	client := &http.Client{Transport: transport, Timeout: 5 * time.Second}
	defer transport.CloseIdleConnections()
	started := time.Now().UTC()
	pairs := []Pair{}
	for i := 1; i <= 3; i++ {
		order := []int{0, 1}
		if i%2 == 0 {
			order = []int{1, 0}
		}
		results := map[int]Measurement{}
		for _, cache := range order {
			url := fmt.Sprintf("%s/analyze?stream=cache&cache=%d", *base, cache)
			warm := measure(client, url, 100, *c)
			if warm.Failed > 0 {
				panic("warmup validation failed")
			}
			results[cache] = measure(client, url, *n, *c)
		}
		p := Pair{Pair: i, Without: results[0], With: results[1]}
		p.Gain = 100 * (p.Without.MeanMS - p.With.MeanMS) / p.Without.MeanMS
		pairs = append(pairs, p)
		fmt.Printf("pair=%d bypass=%.3fms cache=%.3fms improvement=%.2f%% errors=%d/%d\n", i, p.Without.MeanMS, p.With.MeanMS, p.Gain, p.Without.Failed, p.With.Failed)
	}
	result := map[string]any{"client": "Go net/http on Windows host through localhost NGINX ingress", "base": *base, "started_at": started, "completed_at": time.Now().UTC(), "concurrency": *c, "pairs": pairs}
	data, err := json.MarshalIndent(result, "", "  ")
	if err != nil {
		panic(err)
	}
	if err = os.WriteFile(*output, append(data, '\n'), 0644); err != nil {
		panic(err)
	}
}
