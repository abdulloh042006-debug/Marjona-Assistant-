package main

import (
	"bytes"
	"embed"
	"encoding/json"
	"image"
	"image/png"
	"math/rand"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"
)

//go:embed spritesheet.png extras.png
var art embed.FS
var modes = []string{"Erkatoy", "Sho‘x", "Jahldor (ixtiyoriy)"}
var soft = []string{"E-e, ehtiyot bo‘ling-da!", "Voy, meni sal avaylang!", "Mayli, yana urinib ko‘ramiz."}
var playful = []string{"Meni raketa deb o‘yladingizmi?", "Voy, sho‘xlik ham kerak!", "Hali ham uchyapman-ku!"}
var roast = []string{"Jin ursin, yana uchdim!", "Voy dod, bu nima bo‘ldi!", "E, bo‘ldi-da, sal ehtiyot!", "Chort, yana yiqildim!", "Dabba qo‘nish bo‘ldi!", "Latta kabi uchib ketdim!"}
var affection = []string{"Salom, do‘stim! Men Bolam.", "Ishlaringizga omad!", "Birga biror qiziq ish qilamizmi?", "Yana uchrashdik!", "Meni Bolam deb chaqiring!"}

func atlas() (map[string][]image.Image, error) {
	b, e := art.ReadFile("spritesheet.png")
	if e != nil {
		return nil, e
	}
	im, e := png.Decode(bytes.NewReader(b))
	if e != nil {
		return nil, e
	}
	b, e = art.ReadFile("extras.png")
	if e != nil {
		return nil, e
	}
	ex, e := png.Decode(bytes.NewReader(b))
	if e != nil {
		return nil, e
	}
	out := map[string][]image.Image{}
	keys := []string{"idle", "right", "left", "wave", "jump", "oops", "wait", "think", "review"}
	counts := []int{6, 8, 8, 4, 5, 8, 6, 6, 6}
	for row, k := range keys {
		for n := 0; n < counts[row]; n++ {
			out[k] = append(out[k], im.(interface {
				SubImage(image.Rectangle) image.Image
			}).SubImage(image.Rect(n*192, row*208, (n+1)*192, (row+1)*208)))
		}
	}
	for n := 0; n < 16; n++ {
		out["look"] = append(out["look"], im.(interface {
			SubImage(image.Rectangle) image.Image
		}).SubImage(image.Rect((n%8)*192, (9+n/8)*208, (n%8+1)*192, (10+n/8)*208)))
	}
	for n := 0; n < 4; n++ {
		f := ex.(interface {
			SubImage(image.Rectangle) image.Image
		}).SubImage(image.Rect(n*192, 0, (n+1)*192, 208))
		out["climb"] = append(out["climb"], f)
		out["climb_left"] = append(out["climb_left"], f)
		out["sit"] = append(out["sit"], ex.(interface {
			SubImage(image.Rectangle) image.Image
		}).SubImage(image.Rect(n*192, 208, (n+1)*192, 416)))
	}
	return out, nil
}
func configPath() string {
	d, e := os.UserConfigDir()
	if e != nil {
		return ""
	}
	return filepath.Join(d, "Bolam", "roast-phrases.txt")
}
func custom(path string, mode int) []string {
	if mode != 2 || path == "" {
		return nil
	}
	s, e := os.Stat(path)
	if e != nil || s.Size() > 8192 {
		return nil
	}
	b, e := os.ReadFile(path)
	if e != nil || !utf8.Valid(b) {
		return nil
	}
	var out []string
	for _, l := range strings.Split(string(b), "\n") {
		l = strings.TrimSpace(l)
		if l != "" && !strings.HasPrefix(l, "#") && utf8.RuneCountInString(l) >= 3 && utf8.RuneCountInString(l) <= 90 && !strings.ContainsAny(l, "\x00\r\t") {
			out = append(out, l)
			if len(out) == 64 {
				break
			}
		}
	}
	return out
}
func choose(l []string) string { return l[rand.Intn(len(l))] }
func grumpy(mode int, path string) string {
	switch mode {
	case 1:
		return choose(playful)
	case 2:
		return choose(append(append([]string{}, roast...), custom(path, mode)...))
	default:
		return choose(soft)
	}
}

type bridgeEvent struct {
	Version int     `json:"version"`
	ID      string  `json:"id"`
	Created float64 `json:"created_at"`
	Mood    string  `json:"mood"`
	Text    string  `json:"text"`
}

func bridge(path, last string, now time.Time) (bridgeEvent, bool) {
	var e bridgeEvent
	st, err := os.Stat(path)
	if err != nil || st.Size() > 4096 || !st.Mode().IsRegular() {
		return e, false
	}
	b, err := os.ReadFile(path)
	if err != nil || json.Unmarshal(b, &e) != nil {
		return e, false
	}
	age := float64(now.UnixNano())/1e9 - e.Created
	if e.Version != 1 || len(e.ID) != 36 || e.ID == last || age < -2 || age > 30 || !utf8.ValidString(e.Text) || utf8.RuneCountInString(e.Text) > 90 || strings.ContainsAny(e.Text, "\x00\r\n\t") {
		return e, false
	}
	if e.Mood != "friendly" && e.Mood != "playful" && e.Mood != "grumpy" {
		return e, false
	}
	return e, e.Text != ""
}
