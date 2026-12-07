// Package store keeps windows in Redis so every replica observes shared state.
package store

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
	"local-stats/internal/stats"
)

var ErrFull = errors.New("maximum number of streams reached")

type Redis struct{ Client *redis.Client }

// Appending and taking the PREVIOUS window are one atomic operation. A repeated
// HTTP POST is a new event (at-least-once callers must deduplicate upstream).
var appendScript = redis.NewScript(`
if redis.call('SISMEMBER', KEYS[3], ARGV[1]) == 0 then
  if redis.call('SCARD', KEYS[3]) >= 100 then return redis.error_reply('STREAM_LIMIT') end
  redis.call('SADD', KEYS[3], ARGV[1])
end
local old = redis.call('LRANGE', KEYS[1], 0, -1)
redis.call('RPUSH', KEYS[1], ARGV[2])
redis.call('LTRIM', KEYS[1], -50, -1)
redis.call('INCR', KEYS[2])
return old
`)

var snapshotScript = redis.NewScript(`
local version = redis.call('GET', KEYS[2]) or '0'
local cache = ''
if ARGV[1] == '1' then
 cache = redis.call('GET', KEYS[3] .. version) or ''
end
if cache ~= '' then return {version, cache} end
local rows = redis.call('LRANGE', KEYS[1], 0, -1)
return {version, '', unpack(rows)}
`)

func New(addr string) *Redis {
	return &Redis{Client: redis.NewClient(&redis.Options{
		Addr: addr, PoolSize: 32, DialTimeout: 2 * time.Second,
		ReadTimeout: time.Second, WriteTimeout: time.Second, MaxRetries: 1,
	})}
}

func keys(stream string) []string {
	// This project uses standalone Redis, not Redis Cluster.
	return []string{"stats:window:" + stream, "stats:version:" + stream, "stats:cache:" + stream + ":"}
}

func decode(values []interface{}) ([]stats.Sample, error) {
	h := make([]stats.Sample, 0, len(values))
	for _, value := range values {
		raw, ok := value.(string)
		if !ok {
			return nil, errors.New("invalid Redis response")
		}
		var sample stats.Sample
		if err := json.Unmarshal([]byte(raw), &sample); err != nil {
			return nil, err
		}
		h = append(h, sample)
	}
	return h, nil
}

func (r *Redis) Append(ctx context.Context, stream string, sample stats.Sample) ([]stats.Sample, error) {
	b, err := json.Marshal(sample)
	if err != nil {
		return nil, err
	}
	k := keys(stream)
	v, err := appendScript.Run(ctx, r.Client, []string{k[0], k[1], "stats:streams"}, stream, string(b)).Slice()
	if err != nil {
		if err.Error() == "STREAM_LIMIT" {
			return nil, ErrFull
		}
		return nil, err
	}
	return decode(v)
}

func (r *Redis) Analyze(ctx context.Context, stream string, cache bool) (stats.Summary, bool, error) {
	k := keys(stream)
	flag := "0"
	if cache {
		flag = "1"
	}
	v, err := snapshotScript.Run(ctx, r.Client, k, flag).Slice()
	if err != nil {
		return stats.Summary{}, false, err
	}
	if len(v) < 2 {
		return stats.Summary{}, false, errors.New("short Redis response")
	}
	version, ok := v[0].(string)
	if !ok {
		return stats.Summary{}, false, errors.New("invalid version")
	}
	cached, ok := v[1].(string)
	if !ok {
		return stats.Summary{}, false, errors.New("invalid cache")
	}
	if cached != "" {
		var s stats.Summary
		err = json.Unmarshal([]byte(cached), &s)
		return s, true, err
	}
	h, err := decode(v[2:])
	if err != nil {
		return stats.Summary{}, false, err
	}
	s := stats.Summarize(h)
	if cache && len(h) > 0 {
		b, _ := json.Marshal(s)
		// A cache write failure must not discard a valid computed response.
		// Versioned keys prevent stale data after concurrent ingestion.
		_ = r.Client.Set(ctx, fmt.Sprintf("%s%s", k[2], version), b, 30*time.Second).Err()
	}
	return s, false, nil
}
