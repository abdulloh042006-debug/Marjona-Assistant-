package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"math/rand"
	"os"
	"os/exec"
	"runtime"
	"testing"
)

func synthetic(t *testing.T) []int16 {
	t.Helper()
	b, err := os.ReadFile("../linux/demo-uz.wav")
	if err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(b)
	if hex.EncodeToString(digest[:]) != "1b54e54f5f73c2898b8f783c03d9051fb72ce463e6cef181b10e0c8beec5b5e0" {
		t.Fatal("expected synthetic clip")
	}
	pcm, e := readWAV(b)
	if e != nil {
		t.Fatal(e)
	}
	return pcm
}
func gap(pcm []int16, ms int) []int16 {
	a := append([]int16{}, pcm[:740*16]...)
	a = append(a, make([]int16, ms*16)...)
	return append(a, pcm[740*16:]...)
}
func frames(pcm []int16, step int) [][]int16 {
	var g gate
	var packets [][]int16
	for len(pcm) > 0 {
		end := min(step, len(pcm))
		packets = append(packets, g.feed(pcm[:end])...)
		pcm = pcm[end:]
	}
	return append(packets, g.feed(make([]int16, rate))...)
}
func TestGate(t *testing.T) {
	pcm := synthetic(t)
	for _, n := range []int{1, 319, 320, 2000, 8100, 100000} {
		for _, g := range []int{0, 620, 1000, 1400} {
			a := frames(gap(pcm, g), n)
			want := 1
			if g >= 1000 {
				want = 2
			}
			if len(a) != want {
				t.Fatalf("gap %d chunk %d, got %d", g, n, len(a))
			}
			for _, p := range a {
				if len(p) < 2*pad || len(p) > maxSpeech+2*pad {
					t.Errorf("size %d", len(p))
				}
			}
		}
	}
}
func TestBackground(t *testing.T) {
	for _, level := range []int16{0, 21, 602, 1500, 8500, 32767} {
		samples := make([]int16, rate*9)
		for i := range samples {
			samples[i] = level
			if i%2 == 0 {
				samples[i] = -level
			}
		}
		for _, p := range frames(samples, 2000) {
			if p != nil {
				t.Errorf("tone %d", level)
			}
		}
	}
	rnd := rand.New(rand.NewSource(14))
	samples := make([]int16, rate*4)
	for i := range samples {
		samples[i] = int16(rnd.Intn(2079) - 1039)
	}
	for _, p := range frames(samples, 2000) {
		if p != nil {
			t.Fatal("noise")
		}
	}
}
func TestGuard(t *testing.T) {
	// Alternating quiet/strong frames keep a continuous utterance active.
	samples := make([]int16, rate*10)
	for i := range samples {
		if i/hop%4 != 0 {
			samples[i] = 5000
		}
	}
	p := frames(samples, 2000)
	if len(p) != 1 || p[0] != nil {
		t.Fatal("hard cap")
	}
}
func TestMeter(t *testing.T) {
	v, peak := rms([]int16{-32768, 32767})
	if peak != 32768 || v < 32767 {
		t.Fatal("level")
	}
	if _, err := readWAV([]byte("RIFF")); err == nil {
		t.Fatal("short WAV")
	}
	if _, err := readWAV(make([]byte, 70)); err == nil {
		t.Fatal("bad signature")
	}
}

// Linux native libvosk feeding exactly the same Windows grammar, PCM, gate and
// decision code. This never starts WinMM, a microphone or an external app.
func TestVoskBridge(t *testing.T) {
	if runtime.GOOS != "linux" || os.Getenv("MARJONA_REPLAY") != "1" {
		t.Skip("run after staging assets with MARJONA_REPLAY=1 on Linux")
	}
	pcm := synthetic(t)
	var batches [][]byte
	type unit struct {
		name   string
		blocks int
		want   int
	}
	var tests []unit
	for _, tc := range []struct {
		name string
		clip []int16
		want int
	}{
		{"plain", pcm, 1}, {"pause620", gap(pcm, 620), 1}, {"incomplete", pcm[:1760*16], 0},
		{"prefix", pcm[:740*16], 0}, {"pause1000", gap(pcm, 1000), 0}, {"pause1400", gap(pcm, 1400), 0},
	} {
		start := len(batches)
		for _, block := range frames(tc.clip, 2000) {
			if len(block) == 0 {
				t.Fatal("unexpected guard")
			}
			var buf bytes.Buffer
			if err := binary.Write(&buf, binary.LittleEndian, block); err != nil {
				t.Fatal(err)
			}
			batches = append(batches, buf.Bytes())
		}
		tests = append(tests, unit{tc.name, len(batches) - start, tc.want})
	}
	data, _ := json.Marshal(batches)
	cmd := exec.Command("python3", "-IB", "../tools/replay.py")
	cmd.Stdin = bytes.NewReader(data)
	cmd.Stderr = os.Stderr
	out, err := cmd.Output()
	if err != nil {
		t.Fatal(err)
	}
	var hits []result
	if json.Unmarshal(out, &hits) != nil || len(hits) != len(batches) {
		t.Fatal("missing results")
	}
	i := 0
	for _, tc := range tests {
		count := 0
		for j := 0; j < tc.blocks; j++ {
			r := hits[i]
			seconds := float64(len(batches[i])) / (2 * rate)
			i++
			decision := classify(r, seconds)
			t.Logf("%s %.3fs %q -> %+v", tc.name, seconds, r.Text, decision)
			if decision.Auto && decision.Key == "calculator" {
				count++
			} else if decision.Key != "" {
				t.Errorf("%s: unexpected proposal", tc.name)
			}
			if count != tc.want && tc.want == 1 {
				t.Logf("timings %+v", r.Result)
			}
		}
		if count != tc.want {
			t.Errorf("%s: got %d automatic, expected %d", tc.name, count, tc.want)
		}
	}
}
