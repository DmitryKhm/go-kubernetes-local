package main

import (
	"encoding/json"
	"local-stats/internal/evaluation"
	"os"
)

func main() {
	results := []evaluation.Result{}
	ok := true
	for _, seed := range []int64{7, 42, 20261207} {
		r := evaluation.Run(seed, 10000)
		results = append(results, r)
		ok = ok && r.Passed
	}
	e := json.NewEncoder(os.Stdout)
	e.SetIndent("", "  ")
	if err := e.Encode(results); err != nil {
		panic(err)
	}
	if !ok {
		os.Exit(1)
	}
}
