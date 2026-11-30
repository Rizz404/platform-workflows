package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"time"
)

func handler() http.Handler {
	mux := http.NewServeMux()
	client := &http.Client{Timeout: 2 * time.Second}

	mux.HandleFunc("/api/health", func(w http.ResponseWriter, r *http.Request) {
		if dependency := os.Getenv("DEPENDENCY_URL"); dependency != "" {
			resp, err := client.Get(dependency)
			if err != nil {
				http.Error(w, "dependency unavailable", http.StatusServiceUnavailable)
				return
			}
			defer resp.Body.Close()

			if resp.StatusCode != http.StatusOK {
				http.Error(w, "dependency unhealthy", http.StatusServiceUnavailable)
				return
			}
		}

		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]string{"status": "ok"})
	})

	return mux
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}

	server := &http.Server{
		Addr:              ":" + port,
		Handler:           handler(),
		ReadHeaderTimeout: 5 * time.Second,
	}

	log.Fatal(server.ListenAndServe())
}
