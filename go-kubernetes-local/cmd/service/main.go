package main

import (
	"context"
	"local-stats/internal/api"
	"local-stats/internal/store"
	"log"
	"net/http"
	"net/http/pprof"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	workers, _ := strconv.Atoi(env("WORKERS", "4"))
	redis := store.New(env("REDIS_ADDR", "localhost:6379"))
	defer redis.Client.Close()
	workerCtx, cancelWorkers := context.WithCancel(context.Background())
	s := api.New(workerCtx, redis, workers, func(c context.Context) error { return redis.Client.Ping(c).Err() })
	httpServer := &http.Server{Addr: ":8080", Handler: s.Handler(), ReadHeaderTimeout: 3 * time.Second, ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, IdleTimeout: 60 * time.Second, MaxHeaderBytes: 8192}
	// pprof is deliberately separate and never referenced by the Ingress.
	debugMux := http.NewServeMux()
	debugMux.HandleFunc("/debug/pprof/", pprof.Index)
	debugMux.HandleFunc("/debug/pprof/profile", pprof.Profile)
	debugMux.HandleFunc("/debug/pprof/symbol", pprof.Symbol)
	debugMux.HandleFunc("/debug/pprof/trace", pprof.Trace)
	debugServer := &http.Server{Addr: env("DEBUG_ADDR", "127.0.0.1:6060"), Handler: debugMux, ReadHeaderTimeout: 3 * time.Second}
	go func() {
		if err := debugServer.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Printf("debug: %v", err)
		}
	}()
	go func() {
		log.Printf("listening :8080, workers=%d", workers)
		if err := httpServer.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Printf("http: %v", err)
			stop()
		}
	}()
	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = httpServer.Shutdown(shutdownCtx)
	_ = debugServer.Shutdown(shutdownCtx)
	cancelWorkers()
	s.Wait()
}
