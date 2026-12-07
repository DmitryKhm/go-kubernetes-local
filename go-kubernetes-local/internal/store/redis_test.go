package store

import (
	"context"
	"local-stats/internal/stats"
	"os"
	"strconv"
	"sync"
	"testing"
	"time"
)

func TestRedisAtomicWindowAndCache(t *testing.T) {
	addr := os.Getenv("REDIS_TEST_ADDR")
	if addr == "" {
		t.Skip("requires real Redis: REDIS_TEST_ADDR")
	}
	r := New(addr)
	defer r.Client.Close()
	ctx := context.Background()
	stream := "test_" + strconv.FormatInt(time.Now().UnixNano(), 10)
	k := keys(stream)
	t.Cleanup(func() { r.Client.Del(ctx, k[0], k[1]); r.Client.SRem(ctx, "stats:streams", stream) })
	var wg sync.WaitGroup
	for i := 0; i < 100; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if _, err := r.Append(ctx, stream, stats.Sample{CPU: 10, RPS: 100}); err != nil {
				t.Error(err)
			}
		}()
	}
	wg.Wait()
	s, hit, err := r.Analyze(ctx, stream, true)
	if err != nil || hit || s.Count != 50 || s.RPS != 100 {
		t.Fatalf("%+v %v %v", s, hit, err)
	}
	_, hit, err = r.Analyze(ctx, stream, true)
	if err != nil || !hit {
		t.Fatalf("cache %v %v", hit, err)
	}
	if _, err = r.Append(ctx, stream, stats.Sample{CPU: 20, RPS: 200}); err != nil {
		t.Fatal(err)
	}
	s, hit, err = r.Analyze(ctx, stream, true)
	if err != nil || hit || s.RPS != 102 {
		t.Fatalf("stale snapshot %+v %v %v", s, hit, err)
	}
	version, _ := r.Client.Get(ctx, k[1]).Int()
	if version != 101 {
		t.Fatal(version)
	}
}
