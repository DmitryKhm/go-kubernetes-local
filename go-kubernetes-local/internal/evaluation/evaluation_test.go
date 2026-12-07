package evaluation

import "testing"

func TestSyntheticQuality(t *testing.T) {
	for _, seed := range []int64{7, 42, 20261207} {
		r := Run(seed, 10000)
		if !r.Passed || r.Recall < 90 {
			t.Fatalf("%+v", r)
		}
	}
}
