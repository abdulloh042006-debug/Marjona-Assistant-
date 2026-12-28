//go:build windows && amd64

package main

import (
	"context"
	"fmt"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

var user = syscall.NewLazyDLL("user32.dll")
var gdi = syscall.NewLazyDLL("gdi32.dll")

//go:uintptrescapes
func ui(proc string, args ...uintptr) uintptr { v, _, _ := user.NewProc(proc).Call(args...); return v }

//go:uintptrescapes
func draw(proc string, args ...uintptr) uintptr { v, _, _ := gdi.NewProc(proc).Call(args...); return v }

const (
	idToggle = 10 + iota
	idDemo
	idDraft
	idDone
	idYes
	idNo
	idHelp
	idTitle
	idType
	idStatus
	idSignal
	idText
	idPrompt
	idLabel
	idMode
)
const (
	paper = 0xeff0f2 // COLORREF BGR
	ink   = 0x20120b
	aqua  = 0xe4e864
	steel = 0xccc3b6
)

type classEx struct {
	size, style                                       uint32
	wndProc                                           uintptr
	classExtra, winExtra                              int32
	instance, icon, cursor, bg, menu, name, smallIcon uintptr
}
type message struct {
	hwnd           uintptr
	msg            uint32
	wparam, lparam uintptr
	ms             uint32
	x, y           int32
	private        uint32
}
type panel struct {
	h, instance, brush             uintptr
	fonts                          []uintptr
	ids                            map[int]uintptr
	epoch                          atomic.Uint64
	job                            uint64
	in                             chan signal
	cancel                         context.CancelFunc
	demo, ready, stopping, closing bool
	logic                          session
	previewAt                      time.Time
}

var win panel

func set(h uintptr, txt string) { p := u16(txt); ui("SetWindowTextW", h, uintptr(unsafe.Pointer(p))) }
func enabled(h uintptr, on bool) {
	v := uintptr(0)
	if on {
		v = 1
	}
	ui("EnableWindow", h, v)
}
func (w *panel) label(id int, t string) { set(w.ids[id], t) }
func (w *panel) notice(t string)        { w.label(idPrompt, t) }
func (w *panel) advance() {
	v := (w.epoch.Load() &^ 1) + 2
	if w.logic.mode != "" && w.logic.wait.Key == "" {
		v++
	}
	w.epoch.Store(v)
}
func (w *panel) refresh() {
	live := w.ready && !w.stopping
	busy := w.cancel != nil
	ask := w.logic.wait.Key != ""
	free := w.logic.mode != ""
	active := live && !ask
	enabled(w.ids[idToggle], !w.stopping && !w.demo && !w.closing)
	enabled(w.ids[idDemo], !busy && !w.closing)
	enabled(w.ids[idDraft], active && !free)
	enabled(w.ids[idDone], active && free)
	enabled(w.ids[idYes], live && ask && time.Since(w.previewAt) >= 450*time.Millisecond)
	enabled(w.ids[idNo], live && (ask || free || w.logic.draft != ""))
	enabled(w.ids[idHelp], !ask)
	w.label(idText, w.logic.draft)
	mode := "Buyruq   •   «Yordamchi, kalkulyatorni och»"
	switch w.logic.mode {
	case "dictate":
		mode = "Diktovka   •   Qoralama faqat shu oynada qoladi"
	case "search":
		mode = "Qidiruv   •   So‘rovni ayting, so‘ng «Yakunlash»ni bosing"
	case "site":
		mode = "Sayt   •   Google, YouTube, GitHub yoki Vikipediya"
	}
	if w.logic.asleep {
		mode = "Kutish   •   «Yordamchi, tingla» deb uyg‘oting"
	}
	if ask {
		mode = "Tasdiq kutilmoqda   •   Ovoz bilan tasdiqlab bo‘lmaydi"
	}
	w.label(idMode, mode)
	toggle := "Mikrofonni yoqish"
	status := "Mikrofon o‘chiq"
	switch {
	case w.stopping:
		toggle = "To‘xtatilmoqda…"
		status = "Oqim yopilmoqda"
	case w.demo:
		status = "Mikrofonsiz sinov"
	case live:
		toggle = "Mikrofonni o‘chirish"
		status = "Tinglayapman   •   16 kHz"
	case busy:
		toggle = "Bekor qilish"
		status = "Tayyorlanmoqda…"
	}
	w.label(idStatus, status)
	w.label(idToggle, toggle)
	if !live {
		w.label(idSignal, "Ovoz saqlanmaydi   •   Nutq shu qurilmada taniladi")
	}
}
func (w *panel) stop() {
	w.logic.reset()
	w.advance()
	if w.cancel != nil {
		w.stopping = true
		w.cancel()
	}
	w.refresh()
}
func (w *panel) start(demo bool) {
	if w.cancel != nil || w.closing {
		return
	}
	w.job++
	w.demo = demo
	w.logic.reset()
	w.advance()
	ctx, cancel := context.WithCancel(context.Background())
	w.cancel = cancel
	w.refresh()
	if demo {
		w.notice("Sun’iy o‘zbekcha namuna tekshirilmoqda. Mikrofon o‘chiq.")
	} else {
		w.notice("Model ochilmoqda. «Tinglayapman» yozuvi ko‘ringach, buyruqni ayting.")
	}
	go worker(ctx, w.job, demo, &w.epoch, w.in)
}
func (w *panel) ask(key, text string) {
	now := time.Now()
	label := w.logic.preview(key, text, now)
	if label == "" {
		w.notice("So‘rov bo‘sh yoki ruxsat etilgan manzil topilmadi. Hech narsa yuborilmadi.")
		return
	}
	w.previewAt = now
	w.logic.mode = ""
	w.advance()
	w.notice(label + "\r\n25 soniya ichida tasdiqlang. «Bekor qilish» amalni to‘xtatadi.")
}
func (w *panel) finish() {
	switch w.logic.mode {
	case "site", "search":
		w.ask(w.logic.mode, w.logic.draft)
	case "dictate":
		w.logic.mode = ""
		w.advance()
		w.notice("Qoralama tayyor. Kerak bo‘lsa matnni o‘zingiz tanlab nusxalang. Ilova uni yubormaydi.")
	default:
		w.notice("Diktovka hali boshlanmadi.")
	}
}
func (w *panel) begin(key string) {
	w.logic.asleep = false
	w.logic.mode = key
	w.logic.draft = ""
	w.advance()
	w.notice("Qisqa jumlalarni ayting. Maxfiy ma’lumot aytmang. Tugagach «Yakunlash»ni bosing.")
}
func (w *panel) action(key, text string) {
	if !dispatch(key, text, w.h) {
		w.notice("Amal to‘liq bajarilmadi. Kerakli dastur va Windows sozlamalarini tekshiring.")
		return
	}
	if key == "editor+dictate" {
		w.begin("dictate")
		return
	}
	w.notice("So‘rov Windows’ga uzatildi. " + actions[key] + ".")
}
func (w *panel) help() {
	w.notice("«Yordamchi, soat necha», «Yordamchi, fayllarni och», «Yordamchi, matn yoz», «Yordamchi, to‘xta». Mahalliy Vosk 0.3.45 va o‘zbek modeli 0.22. Apache 2.0.")
}
func (w *panel) press(id int) {
	if w.stopping || w.closing {
		return
	}
	switch id {
	case idToggle:
		if w.demo {
			return
		}
		if w.cancel == nil {
			w.start(false)
		} else {
			w.stop()
		}
		return
	case idDemo:
		w.start(true)
		return
	case idHelp:
		if w.logic.wait.Key == "" {
			w.help()
		}
		return
	}
	if !w.ready {
		return
	}
	if id == idNo {
		w.logic.reset()
		w.advance()
		w.notice("Bekor qilindi. Qoralama tozalandi.")
		w.refresh()
		return
	}
	if w.logic.wait.Key != "" {
		if id != idYes || time.Since(w.previewAt) < 450*time.Millisecond {
			return
		}
		key, text := w.logic.wait.take(time.Now())
		w.logic.reset()
		w.advance()
		if key != "" {
			w.action(key, text)
		} else {
			w.notice("Tasdiq uchun vaqt tugadi.")
		}
	} else if id == idDone {
		w.finish()
	} else if id == idDraft && w.logic.mode == "" {
		w.begin("dictate")
	}
	w.refresh()
}
func (w *panel) heard(c choice) {
	now := time.Now()
	op := w.logic.voice(c, now)
	switch op {
	case "run_calc":
		w.action("calculator", "")
	case "preview":
		w.ask(c.Key, "")
	case "stop":
		w.stop()
	case "wake", "check":
		w.notice("Eshityapman. Buyruqni «Yordamchi» bilan boshlang.")
	case "sleep":
		w.notice("Kutish rejimi. Mikrofon yoqilgan. Butunlay to‘xtatish uchun mikrofon tugmasini bosing.")
	case "cancel":
		w.advance()
		w.notice("Bekor qilindi.")
	case "dictate", "site", "search":
		w.begin(op)
	case "time":
		w.notice("Hozir soat " + now.Format("15:04"))
	case "date":
		w.notice("Bugun " + now.Format("02.01.2006"))
	case "help":
		w.help()
	case "finish":
		w.finish()
	case "period", "comma", "question", "undo_word", "restart_text":
		if w.logic.mode == "" {
			return
		}
		s := w.logic.draft
		switch op {
		case "undo_word":
			parts := strings.Fields(s)
			if len(parts) > 0 {
				s = strings.Join(parts[:len(parts)-1], " ")
			}
		case "restart_text":
			s = ""
		default:
			if s != "" && len([]rune(s)) < 400 {
				s += map[string]string{"period": ".", "comma": ",", "question": "?"}[op]
			}
		}
		w.logic.draft = s
	case "unknown":
		w.notice("Buyruq aniq tanilmadi. «Yordamchi, kalkulyatorni och» deb to‘liq ayting.")
	default:
		return
	}
	w.refresh()
}
func (w *panel) receive(s signal) {
	if w.cancel == nil || s.id != w.job {
		return
	}
	if s.kind == "done" {
		w.cancel()
		w.cancel = nil
		w.ready = false
		w.stopping = false
		w.demo = false
		w.logic.reset()
		w.advance()
		if w.closing {
			ui("DestroyWindow", w.h)
			return
		}
		w.refresh()
		if s.info != "" {
			w.notice(s.info)
		} else {
			w.notice("Mikrofon o‘chiq. Qayta tinglash uchun tugmani bosing.")
		}
		return
	}
	if w.stopping || w.closing {
		return
	}
	switch s.kind {
	case "ready":
		w.ready = true
		w.refresh()
		w.notice("Tinglayapman. «Yordamchi, kalkulyatorni och» deb ayting.")
	case "meter":
		n := min(12, s.meter/350)
		clip := ""
		if s.peak >= 32760 {
			clip = "   •   Juda baland"
		}
		w.label(idSignal, fmt.Sprintf("Signal   %s%s     RMS %d     Kechikish %d%s", strings.Repeat("▮", n), strings.Repeat("·", 12-n), s.meter, s.late, clip))
	default:
		if s.tag != w.epoch.Load() || !w.ready {
			return
		}
		if !s.posted.IsZero() && time.Since(s.posted) > 2500*time.Millisecond {
			w.stop()
			return
		}
		if s.kind == "choice" {
			w.heard(s.key)
			return
		}
		if w.logic.wait.Key != "" {
			return
		}
		if s.kind == "warning" {
			w.notice(s.info)
			return
		}
		if s.kind == "draft" {
			if err := w.logic.addText(s.info); err != nil {
				w.notice(err.Error())
			} else {
				w.label(idText, w.logic.draft)
				w.notice("Qoralamani tekshiring. Davom eting yoki «Yakunlash»ni bosing.")
			}
		}
	}
}
func (w *panel) tick() {
	if p := &w.logic.wait; p.Key != "" {
		if time.Now().After(p.Deadline) {
			w.logic.reset()
			w.advance()
			w.refresh()
			w.notice("Tasdiq vaqti tugadi. Hech narsa bajarilmadi.")
		} else if time.Since(w.previewAt) >= 450*time.Millisecond {
			enabled(w.ids[idYes], true)
		}
	}
	for i := 0; i < 24; i++ {
		select {
		case s := <-w.in:
			w.receive(s)
		default:
			return
		}
	}
}
