package main

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestHealth(t *testing.T) {
	r := httptest.NewRecorder()
	handler().ServeHTTP(r, httptest.NewRequest(http.MethodGet, "/api/health", nil))
	if r.Code != http.StatusOK || !strings.Contains(r.Body.String(), `"status":"ok"`) {
		t.Fatal("unexpected health response")
	}
}
