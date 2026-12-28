//go:build windows && amd64

package main

import (
	"runtime"
	"strings"
	"syscall"
	"unsafe"
)

func font(size int32, weight uintptr) uintptr {
	f := u16("Segoe UI")
	return draw("CreateFontW", uintptr(-size), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, uintptr(unsafe.Pointer(f)))
}
func (w *panel) control(id int, className, title string, x, y, sx, sy, style uintptr, fi int) bool {
	cl, txt := u16(className), u16(title)
	h := ui("CreateWindowExW", 0, uintptr(unsafe.Pointer(cl)), uintptr(unsafe.Pointer(txt)), 0x50000000|style, x, y, sx, sy, w.h, uintptr(id), w.instance, 0)
	if h == 0 {
		return false
	}
	w.ids[id] = h
	ui("SendMessageW", h, 0x30, w.fonts[fi], 1)
	return true
}
func (w *panel) setup() bool {
	w.fonts = []uintptr{font(16, 400), font(27, 650), font(14, 600), font(21, 600)}
	makeControl := w.control
	for _, a := range []struct {
		id                  int
		title               string
		x, y, width, height uintptr
		font                int
	}{
		{idTitle, "Marjona", 24, 16, 194, 42, 1},
		{idType, "O‘ZBEKCHA    /    MAHALLIY    /    " + version, 210, 27, 328, 28, 2},
		{idStatus, "", 24, 70, 594, 32, 3},
		{idSignal, "", 24, 105, 600, 30, 0},
		{idMode, "", 24, 203, 604, 27, 2},
		{idLabel, "QORALAMA", 24, 232, 200, 21, 2},
		{idPrompt, "", 24, 386, 604, 75, 0},
	} {
		if !makeControl(a.id, "STATIC", a.title, a.x, a.y, a.width, a.height, 0x80, a.font) {
			return false
		}
	}
	if !makeControl(idText, "EDIT", "", 24, 256, 606, 68, 0xa10844, 0) {
		return false
	}
	for _, a := range []struct {
		id                  int
		title               string
		x, y, width, height uintptr
	}{
		{idToggle, "Mikrofonni yoqish", 24, 143, 358, 42},
		{idDemo, "Mikrofonsiz sinov", 394, 143, 236, 42},
		{idDraft, "Yangi diktovka", 24, 334, 296, 36},
		{idDone, "Yakunlash", 332, 334, 298, 36},
		{idNo, "Bekor qilish", 24, 471, 296, 41},
		{idYes, "Tasdiqlash", 332, 471, 298, 41},
		{idHelp, "Yordam", 535, 18, 95, 33},
	} {
		if !makeControl(a.id, "BUTTON", a.title, a.x, a.y, a.width, a.height, 0x10000, 2) {
			return false
		}
	}
	w.refresh()
	w.notice("Mikrofon hozir o‘chiq. Ovoz bilan ishlash uchun uni bir marta yoqing. «Mikrofonsiz sinov» faqat sun’iy namunani taniydi.")
	return ui("SetTimer", w.h, 1, 50, 0) != 0
}
func callback(h, msg, wp, lp uintptr) uintptr {
	w := &win
	switch msg {
	case 0x138: // WM_CTLCOLORSTATIC, also read-only edit controls
		fg := uintptr(paper)
		if lp == w.ids[idStatus] || lp == w.ids[idType] || lp == w.ids[idMode] {
			fg = aqua
		}
		if lp == w.ids[idSignal] || lp == w.ids[idLabel] {
			fg = steel
		}
		draw("SetTextColor", wp, fg)
		draw("SetBkColor", wp, ink)
		return w.brush
	case 0x111:
		id := int(wp & 65535)
		if wp>>16 == 0 && lp != 0 && w.ids[id] == lp && ui("IsWindowEnabled", lp) != 0 {
			w.press(id)
		}
		return 0
	case 0x113:
		if wp == 1 {
			w.tick()
		}
		return 0
	case 0x10:
		if w.closing {
			return 0
		}
		if w.cancel != nil {
			w.closing = true
			w.stop()
			w.notice("Mikrofon va model yopilmoqda…")
		} else {
			ui("DestroyWindow", h)
		}
		return 0
	case 2:
		ui("KillTimer", h, 1)
		ui("PostQuitMessage", 0)
		return 0
	}
	return ui("DefWindowProcW", h, msg, wp, lp)
}

func desktop() int {
	w := &win
	w.ids = make(map[int]uintptr)
	w.in = make(chan signal, 96)
	w.instance, _, _ = kernel.NewProc("GetModuleHandleW").Call(0)
	w.brush = draw("CreateSolidBrush", ink)
	defer func() {
		for _, f := range w.fonts {
			draw("DeleteObject", f)
		}
		draw("DeleteObject", w.brush)
	}()
	name := u16("MarjonaAssistantWindow031")
	defer runtime.KeepAlive(name)
	cl := classEx{style: 3, wndProc: syscall.NewCallback(callback), instance: w.instance,
		cursor: ui("LoadCursorW", 0, 32512), icon: ui("LoadIconW", 0, 32512),
		bg: w.brush, name: uintptr(unsafe.Pointer(name))}
	cl.size = uint32(unsafe.Sizeof(cl))
	if ui("RegisterClassExW", uintptr(unsafe.Pointer(&cl))) == 0 {
		return 3
	}
	defer ui("UnregisterClassW", cl.name, w.instance)
	const style = 0xca0000 // caption, system menu, minimize
	r := [4]int32{0, 0, 654, 534}
	if ui("AdjustWindowRect", uintptr(unsafe.Pointer(&r[0])), style, 0) == 0 {
		return 3
	}
	sx, sy := uintptr(r[2]-r[0]), uintptr(r[3]-r[1])
	title := u16(strings.Join([]string{"Marjona Assistant", "O‘zbekcha"}, "   •   "))
	w.h = ui("CreateWindowExW", 0, cl.name, uintptr(unsafe.Pointer(title)), style, 0x80000000, 0x80000000, sx, sy, 0, 0, w.instance, 0)
	if w.h == 0 {
		return 3
	}
	if !w.setup() {
		ui("DestroyWindow", w.h)
		return 3
	}
	ui("ShowWindow", w.h, 1)
	ui("UpdateWindow", w.h)
	ui("SetFocus", w.ids[idToggle])
	var m message
	for {
		v := int32(ui("GetMessageW", uintptr(unsafe.Pointer(&m)), 0, 0, 0))
		if v == 0 {
			return 0
		}
		if v < 0 {
			return 4
		}
		if m.msg == 0x100 && m.wparam == 9 && ui("IsDialogMessageW", w.h, uintptr(unsafe.Pointer(&m))) != 0 {
			continue
		}
		ui("TranslateMessage", uintptr(unsafe.Pointer(&m)))
		ui("DispatchMessageW", uintptr(unsafe.Pointer(&m)))
	}
}
