package main

import (
	"math"
	"strings"
	"testing"
	"time"
)

func heard(s string, conf float64) result {
	r := result{Text: s}
	words := strings.Fields(s)
	for i, w := range words {
		r.Result = append(r.Result, word{w, conf, float64(i) / float64(len(words)), float64(i+1) / float64(len(words))})
	}
	return r
}
func TestRecognize(t *testing.T) {
	for _, s := range []string{"yordamchi kal kul ya tor och", "yordamchi kalkulyatorni och", "marjona hisoblagichni och", "marjon hisoblagich och"} {
		if c := classify(heard(s, .95), 1.30); c.Key != "calculator" || !c.Auto {
			t.Errorf("missed %q", s)
		}
	}
}
func TestPhonetic(t *testing.T) {
	r := heard("yordamchi kal kul ya tor och", 1)
	r.Result[2].Conf = .49
	if !classify(r, 1.31).Auto {
		t.Fatal("phonetic high mean")
	}
	r.Result[2].Conf = .47
	if classify(r, 1.31).Key != "" {
		t.Fatal("low phoneme")
	}
}
func TestReject(t *testing.T) {
	for _, s := range []string{"", "yordamchi", "kalkulyatorni och", "yordamchi kal kul ya tor", "yordamchi kal kul ya", "yordamchi hisoblagichni ochma", "yordamchi kal kul ya tor och ma", "yordamchi kalkulyatorni och emas", "yordamchi bildirishnomalarni och", "yordamchi nimadir och", "yordamchi och [unk]", "yordamchi tasdiqlayman", "marjon tasdiqlamayman", "ha", "yo‘q", "cmd.exe /c calc", "yordamchi kalkulyatorni och && net"} {
		if c := classify(heard(s, .999), 1.31); c.Key != "" {
			t.Errorf("unsafe %q %v", s, c)
		}
	}
}
func TestAudioTail(t *testing.T) {
	s := "yordamchi kal kul ya tor och"
	for _, n := range []float64{0, .94, 1.46, 7.7, math.Inf(1), math.NaN()} {
		if classify(heard(s, 1), n).Key != "" {
			t.Fatal(n)
		}
	}
	for _, n := range []float64{-.1, 0, .47, 1.1, math.Inf(1), math.NaN()} {
		if classify(heard(s, n), 1.2).Key != "" {
			t.Fatal(n)
		}
	}
	r := heard(s, 1)
	r.Result[0].Word = "x"
	if classify(r, 1.2).Key != "" {
		t.Fatal("mismatch")
	}
	r = heard(s, 1)
	r.Result[2].Start = math.NaN()
	if classify(r, 1.2).Key != "" {
		t.Fatal("time")
	}
}
func TestAllActions(t *testing.T) {
	if len(lex.Grammar) < 450 || len(lex.Actions) < 500 {
		t.Fatal("incomplete dictionary")
	}
	keys := map[string]bool{}
	for phrase, k := range lex.Actions {
		keys[k] = true
		if k == "confirm" || !strings.HasPrefix(phrase, "yordamchi ") && !strings.HasPrefix(phrase, "marjon ") && !strings.HasPrefix(phrase, "marjona ") {
			t.Fatal(phrase)
		}
		c := classify(heard(phrase, 1), 1.3)
		if c.Auto && k != "calculator" {
			t.Fatal(phrase)
		}
		if c.Key != "" && c.Key != k {
			t.Fatal(phrase)
		}
	}
	if len(keys) != 30 {
		t.Fatal("action set changed", len(keys))
	}
}
func TestPreview(t *testing.T) {
	var s session
	now := time.Unix(100, 0)
	if s.preview("editor+dictate", "", now) == "" {
		t.Fatal("preview")
	}
	if s.preview("files", "", now) != "" {
		t.Fatal("replaced preview")
	}
	for _, key := range []string{"confirm", "yes", "tasdiqlayman", "tasdiqlamayman", "calculator", "editor+dictate", ""} {
		if s.voice(choice{key, true}, now) != "wait" || s.wait.Key != "editor+dictate" {
			t.Fatal(key)
		}
	}
	if k, _ := s.wait.take(now.Add(2 * time.Second)); k != "editor+dictate" {
		t.Fatal(k)
	}
	if k, _ := s.wait.take(now); k != "" {
		t.Fatal("duplicate")
	}
	for _, d := range []time.Duration{25 * time.Second, 60 * time.Second} {
		s.preview("calculator+files", "", now)
		if k, _ := s.wait.take(now.Add(d)); k != "" {
			t.Fatal("expired")
		}
	}
	for _, k := range []string{"stop", "cancel"} {
		s.preview("files", "", now)
		if s.voice(choice{k, false}, now) != k || s.wait.Key != "" {
			t.Fatal("cancel")
		}
	}
	if s.preview("shell", "x", now) != "" {
		t.Fatal("shell")
	}
}
func TestState(t *testing.T) {
	var s session
	now := time.Unix(42, 0)
	for _, tc := range [][2]string{{"sleep", "sleep"}, {"calculator", "sleeping"}, {"wake", "wake"}, {"calculator", "run_calc"}, {"calculator", "duplicate"}, {"editor", "preview"}, {"calculator+files", "preview"}, {"site", "site"}, {"stop", "stop"}, {"confirm", "unknown"}} {
		if op := s.voice(choice{tc[0], true}, now); op != tc[1] {
			t.Error(tc, op)
		}
	}
	if s.voice(choice{"calculator", false}, now) != "preview" {
		t.Error("uncertain")
	}
}
func TestDraft(t *testing.T) {
	var s session
	if s.addText("sinov") == nil {
		t.Error("inactive")
	}
	s.mode = "dictate"
	if s.addText("Bugun havo") != nil || s.addText("yaxshi") != nil || s.draft != "Bugun havo yaxshi" {
		t.Fatal("draft")
	}
	for _, x := range []string{"", "[unk]", "parolim", "PIN", "bir\nikki", "kodim", "maxfiy", "1234", "secret", "token", strings.Repeat("a", 401)} {
		if s.addText(x) == nil {
			t.Errorf("unsafe %q", x)
		}
	}
	s.reset()
	if s.draft != "" || s.mode != "" {
		t.Error("clear")
	}
}
func TestDestinations(t *testing.T) {
	for _, bad := range []string{"file:///etc/passwd", "example.org", "https://google.com.evil", "cmd", "google && calc.exe", "javascript:alert(1)"} {
		if queryTarget("site", bad) != "" {
			t.Fatal(bad)
		}
	}
	if queryTarget("site", "GitHub") != "https://github.com/" {
		t.Fatal("missing")
	}
	if q := queryTarget("search", "havo & ob-havo"); q != "https://www.google.com/search?q=havo+%26+ob-havo" {
		t.Fatal(q)
	}
	if queryTarget("search", "parolim") != "" || queryTarget("execute", "x") != "" {
		t.Fatal("unsafe URL")
	}
}

func TestReviewAgreement(t *testing.T) {
	weak := heard("yordamchi hisoblagich och", .92)
	weak.Result[1].Conf = .60
	retry := heard("yordamchi hisoblagichni och", .96)
	for i := range retry.Result {
		retry.Result[i].Start *= .8
		retry.Result[i].End *= .8
	}
	c, e := commandDecision(weak, rate*13/10, func() (result, error) { return retry, nil })
	if e != nil || c.Auto || c.Key != "calculator" {
		t.Fatal("should request UI confirmation", c)
	}
	other := heard("yordamchi daftar och", 1)
	if x, _ := commandDecision(weak, rate*13/10, func() (result, error) { return other, nil }); x.Key != "" {
		t.Fatal("disagreement")
	}
	for _, raw := range []string{"yordamchi hisoblagich", "yordamchi hisoblagich ochma", "yordamchi hisoblagich [unk]", "yordamchi tasdiqlamayman", "yordamchi tasdiqlayman", "yordamchi kal kul ya tor yoz", "yordamchi hisoblagich ochib"} {
		x, _ := commandDecision(heard(raw, .88), rate*13/10, func() (result, error) { t.Fatalf("retried %q", raw); return retry, nil })
		if x.Key != "" {
			t.Error(raw)
		}
	}
	x, _ := commandDecision(weak, 2*rate, func() (result, error) { t.Fatal("truncated suffix"); return retry, nil })
	if x.Key != "" {
		t.Error("ignored suffix")
	}
}
