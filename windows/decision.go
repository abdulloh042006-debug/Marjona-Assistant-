// Package main implements the native Windows edition. Voice recognition,
// decisions and UI approval are separate. The parser cannot execute programs.
package main

import (
	_ "embed"
	"encoding/json"
	"errors"
	"math"
	"net/url"
	"strings"
	"time"
	"unicode"
)

//go:embed commands.json
var commandData []byte

type vocabulary struct {
	Grammar []string
	Actions map[string]string
}

var lex vocabulary

func init() {
	if err := json.Unmarshal(commandData, &lex); err != nil || len(lex.Actions) < 100 {
		panic("invalid commands")
	}
}

type word struct {
	Word             string
	Conf, Start, End float64
}
type result struct {
	Text   string
	Result []word
}
type choice struct {
	Key  string
	Auto bool
}

func norm(text string) string {
	text = strings.Map(func(c rune) rune {
		if strings.ContainsRune("‘’ʻʼ'´", c) {
			return -1
		}
		return unicode.ToLower(c)
	}, text)
	return strings.Join(strings.Fields(text), " ")
}
func classify(r result, seconds float64) choice { return analyse(r, seconds, false) }

// A complete, but uncertain, app request may justify ONE second decoding.
// Both variants must agree on the verb and application. The second must pass
// the normal recognizer limits. It can only suggest a visible, expiring review.
func analyse(r result, seconds float64, review bool) choice {
	if seconds <= 0 || seconds > 7.65 || math.IsNaN(seconds) || len(r.Result) == 0 || len(r.Text) > 220 {
		return choice{}
	}
	words := strings.Fields(r.Text)
	if len(words) != len(r.Result) || len(words) < 2 {
		return choice{}
	}
	worst, total, last := 1., 0., 0.
	for i, w := range r.Result {
		if w.Word != words[i] || w.Conf < 0 || w.Conf > 1 || math.IsNaN(w.Conf) || math.IsNaN(w.End) || math.IsNaN(w.Start) || w.Start < 0 || w.Start > w.End || w.Start < last-.03 || w.End < last || w.End > seconds+.03 {
			return choice{}
		}
		if w.Conf < worst {
			worst = w.Conf
		}
		total += w.Conf
		last = w.End
	}
	// A trailing sound can be an omitted negative ending. Do not guess.
	if last <= 0 || seconds-last > .45 {
		return choice{}
	}
	text := norm(r.Text)
	key := lex.Actions[text]
	if key == "" || strings.Contains(text, "[unk]") {
		return choice{}
	}
	avg := total / float64(len(words))
	if review {
		if worst < .45 || avg < .75 {
			return choice{}
		}
		switch key {
		case "calculator", "editor", "files", "firefox":
			if strings.Contains(text, " och") || strings.HasSuffix(text, " tushir") {
				return choice{key, false}
			}
		}
		return choice{}
	}
	if worst < .70 && !(key == "calculator" && strings.Contains(text, "kal kul ya tor") && worst >= .48 && avg >= .82) {
		return choice{}
	}
	if key == "calculator" {
		_, tail, ok := strings.Cut(text, " ")
		if !ok {
			return choice{}
		}
		switch tail {
		case "kalkulyatorni och", "kalkulyator och", "kalkulatorni och", "hisoblagich och", "hisoblagichni och", "kal kul ya tor och", "kal kul ya torni och":
			return choice{key, true}
		}
		if !strings.Contains(tail, " och") && !strings.HasSuffix(tail, " tushir") {
			return choice{}
		}
	}
	return choice{key, false}
}

var actions = map[string]string{
	"calculator": "Kalkulyatorni ochish", "files": "Fayllarni ochish", "editor": "Notepad ochish",
	"firefox": "Asosiy brauzerda Google sahifasini ochish", "louder": "Ovozni bir pog‘ona oshirish", "quieter": "Ovozni bir pog‘ona pasaytirish",
	"mute": "Ovozni o‘chirish uchun Windows ovoz sozlamalarini ochish", "unmute": "Ovozni yoqish uchun Windows ovoz sozlamalarini ochish", "settings": "Sozlamalarni ochish", "sound": "Ovoz sozlamalarini ochish",
	"calculator+files": "Kalkulyator, so‘ng fayllar", "files+calculator": "Fayllar, so‘ng kalkulyator",
	"editor+dictate": "Notepad ochish va ichki qoralamani boshlash", "search": "Google’da qidirish", "site": "Saytni ochish",
}
var sites = map[string]string{"google": "https://www.google.com/", "youtube": "https://www.youtube.com/", "yutub": "https://www.youtube.com/", "github": "https://github.com/", "git hab": "https://github.com/", "wikipedia": "https://uz.wikipedia.org/", "vikipediya": "https://uz.wikipedia.org/", "chat gpt": "https://chatgpt.com/"}

func safeDraft(in string) (string, error) {
	if strings.Contains(in, "[unk]") || len([]rune(in)) > 400 {
		return "", errors.New("Matn tanilmadi yoki juda uzun.")
	}
	for _, s := range strings.Fields(norm(in)) {
		for _, stem := range []string{"parol", "password", "maxfiy", "tasdiqlash", "karta", "token", "pin", "otp", "secret", "kodim", "login"} {
			if strings.HasPrefix(s, stem) {
				return "", errors.New("Maxfiy matn rad etildi.")
			}
		}
	}
	digits := 0
	for _, c := range in {
		if unicode.IsControl(c) {
			return "", errors.New("Yaroqsiz belgi.")
		}
		if unicode.IsDigit(c) {
			digits++
		}
	}
	if digits >= 4 {
		return "", errors.New("Raqamli kodlar rad etildi.")
	}
	s := strings.Join(strings.Fields(in), " ")
	if s == "" {
		return "", errors.New("Matn bo‘sh.")
	}
	return s, nil
}

type pending struct {
	Key, Text string
	Deadline  time.Time
}

// Only an explicit approval click can call take. Speech has no approval key.
func (p *pending) take(now time.Time) (string, string) {
	key, text := p.Key, p.Text
	if !now.Before(p.Deadline) || actions[key] == "" {
		key = ""
		text = ""
	}
	*p = pending{}
	return key, text
}
func grammar() string { b, _ := json.Marshal(lex.Grammar); return string(b) }

func queryTarget(key, text string) string {
	s, err := safeDraft(text)
	if err != nil {
		return ""
	}
	switch key {
	case "search":
		return "https://www.google.com/search?q=" + url.QueryEscape(s)
	case "site":
		return sites[norm(s)]
	}
	return ""
}

type session struct {
	wait        pending
	mode, draft string
	asleep      bool
	lastCalc    time.Time
}

func (s *session) reset() {
	s.wait = pending{}
	s.asleep = false
	s.mode = ""
	s.draft = ""
}
func (s *session) preview(key, text string, now time.Time) string {
	label := actions[key]
	if label == "" || s.wait.Key != "" {
		return ""
	}
	if key == "search" || key == "site" {
		target := queryTarget(key, text)
		if target == "" || len([]rune(text)) > 100 {
			return ""
		}
		if key == "site" {
			label += " • " + target
		} else {
			label += " • " + text
		}
	}
	s.wait = pending{key, text, now.Add(25 * time.Second)}
	return label
}
func (s *session) addText(text string) error {
	if s.mode == "" || s.wait.Key != "" {
		return errors.New("Diktovka faol emas.")
	}
	newText, err := safeDraft(text)
	if err != nil {
		return err
	}
	full, err := safeDraft(strings.TrimSpace(s.draft + " " + newText))
	if err != nil {
		return err
	}
	if s.mode != "dictate" && len([]rune(full)) > 100 {
		return errors.New("So‘rovni qisqartiring.")
	}
	s.draft = full
	return nil
}

// Speech can request a preview, cancel it, or replay a small direct calculator
// command. There is deliberately no way for a voice input to take a preview.
func (s *session) voice(c choice, now time.Time) string {
	if c.Key == "stop" || c.Key == "cancel" {
		s.reset()
		return c.Key
	}
	if s.wait.Key != "" {
		return "wait"
	}
	if s.asleep && c.Key != "wake" {
		return "sleeping"
	}
	switch c.Key {
	case "", "confirm":
		return "unknown"
	case "wake":
		s.asleep = false
	case "sleep":
		s.asleep = true
	case "search", "site", "dictate":
		s.mode = c.Key
		s.draft = ""
	case "calculator":
		if c.Auto {
			if now.Sub(s.lastCalc) < 2500*time.Millisecond {
				return "duplicate"
			}
			s.lastCalc = now
			return "run_calc"
		}
		return "preview"
	case "time", "date", "finish", "period", "comma", "question", "undo_word", "restart_text", "help", "check":
	default:
		if actions[c.Key] == "" {
			return "unknown"
		}
		return "preview"
	}
	return c.Key
}

func commandDecision(r result, n int, again func() (result, error)) (choice, error) {
	c := classify(r, float64(n)/rate)
	if c.Key != "" || n < 2*pad || n > maxSpeech+2*pad {
		return c, nil
	}
	tentative := analyse(r, float64(n)/rate, true)
	if tentative.Key == "" {
		return choice{}, nil
	}
	retry, e := again()
	if e != nil {
		return choice{}, e
	}
	other := classify(retry, float64(n-rate/5)/rate)
	if other.Key != tentative.Key {
		return choice{}, nil
	}
	return tentative, nil
}
