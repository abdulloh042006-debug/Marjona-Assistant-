package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"time"
)

func TestAtlas(t *testing.T) {
	a, e := atlas()
	if e != nil {
		t.Fatal(e)
	}
	n := 0
	for k, v := range a {
		for _, f := range v {
			if f.Bounds().Dx() != 192 || f.Bounds().Dy() != 208 {
				t.Fatal(k)
			}
			n++
		}
	}
	if n != 85 {
		t.Fatal(n)
	}
}
func TestModes(t *testing.T) {
	p := filepath.Join(t.TempDir(), "phrases")
	os.WriteFile(p, []byte("# hidden\nCustom local test\n"), 0600)
	if len(custom(p, 0)) != 0 || len(custom(p, 1)) != 0 || !slices.Equal(custom(p, 2), []string{"Custom local test"}) {
		t.Fatal("opt-in")
	}
	for i := 0; i < 100; i++ {
		if !slices.Contains(soft, grumpy(0, p)) || !slices.Contains(playful, grumpy(1, p)) {
			t.Fatal("phrase isolation")
		}
	}
}

func TestBridge(t *testing.T) {
	p := filepath.Join(t.TempDir(), "event.json")
	now := time.Now()
	e := bridgeEvent{1, "12345678-1234-1234-1234-123456789012", float64(now.Unix()), "friendly", "Hello"}
	b, _ := json.Marshal(e)
	os.WriteFile(p, b, 0600)
	if _, ok := bridge(p, "", now); !ok {
		t.Fatal("valid")
	}
	if _, ok := bridge(p, e.ID, now); ok {
		t.Fatal("duplicate")
	}
	if _, ok := bridge(p, "", now.Add(31*time.Second)); ok {
		t.Fatal("stale")
	}
	e.Mood = "command"
	b, _ = json.Marshal(e)
	os.WriteFile(p, b, 0600)
	if _, ok := bridge(p, "", now); ok {
		t.Fatal("command")
	}
}
