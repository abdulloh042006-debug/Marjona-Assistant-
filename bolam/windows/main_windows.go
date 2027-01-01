package main

import (
	"image"
	"math"
	"math/rand"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

var u = syscall.NewLazyDLL("user32.dll")
var g = syscall.NewLazyDLL("gdi32.dll")
var k = syscall.NewLazyDLL("kernel32.dll")

func call(d *syscall.LazyDLL, n string, a ...uintptr) uintptr {
	r, _, _ := d.NewProc(n).Call(a...)
	return r
}
func ptr(x any) uintptr     { panic("unused") }
func wide(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

type pt struct{ X, Y int32 }
type rect struct{ L, T, R, B int32 }
type size struct{ W, H int32 }
type msg struct {
	H       uintptr
	M       uint32
	W, L    uintptr
	Time    uint32
	P       pt
	Private uint32
}
type wndclass struct {
	Size, Style                        uint32
	Proc                               uintptr
	ClsExtra, WndExtra                 int32
	Instance, Icon, Cursor, Background uintptr
	Menu, Class                        *uint16
	IconSm                             uintptr
}
type bmi struct {
	Size                   uint32
	Width, Height          int32
	Planes, BitCount       uint16
	Compression, SizeImage uint32
	XPels, YPels           int32
	ClrUsed, ClrImportant  uint32
}

const W = 235
const H = 194
const spriteW = 136
const spriteH = 148

var hwnd, dc, mem, bitmap, old uintptr
var pixels []byte
var frames map[string][]image.Image
var pos pt
var area rect
var mode, behavior int
var state = "idle"
var caption = "Salom, do‘stim! Men Bolam."
var frame, ticks int
var expires = time.Now().Add(5 * time.Second)
var dragging bool
var drag0, origin, last pt
var dragAt time.Time
var vx, vy float64
var flying bool
var targetX int32
var next = time.Now().Add(3 * time.Second)
var perch uintptr
var perchRect rect
var climb bool
var hideUntil time.Time
var bridgeEnabled bool
var lastBridge string

func ui(n string, a ...uintptr) uintptr { return call(u, n, a...) }
func gd(n string, a ...uintptr) uintptr { return call(g, n, a...) }
func say(s string)                      { caption = s; expires = time.Now().Add(4 * time.Second) }
func cursor() pt                        { var p pt; ui("GetCursorPos", uintptr(unsafe.Pointer(&p))); return p }
func work() {
	ui("SystemParametersInfoW", 48, 0, uintptr(unsafe.Pointer(&area)), 0)
	if area.R <= area.L {
		area = rect{0, 0, int32(ui("GetSystemMetrics", 0)), int32(ui("GetSystemMetrics", 1))}
	}
}
func floor() int32 { return area.B - H }
func clamp(v, a, b int32) int32 {
	if v < a {
		return a
	}
	if v > b {
		return b
	}
	return v
}
func validWindow(h uintptr) (rect, bool) {
	var r rect
	if h == 0 || h == hwnd || ui("IsWindow", h) == 0 || ui("IsWindowVisible", h) == 0 {
		return r, false
	}
	ok := ui("GetWindowRect", h, uintptr(unsafe.Pointer(&r))) != 0
	return r, ok && r.R-r.L > 220 && r.B-r.T > 100 && r.T > area.T+H && r.L >= area.L && r.R <= area.R
}
func paint() {
	if len(pixels) == 0 {
		return
	}
	for i := range pixels {
		pixels[i] = 0
	}
	fs := frames[state]
	if len(fs) == 0 {
		fs = frames["idle"]
	}
	im := fs[(ticks/4)%len(fs)]
	b := im.Bounds()
	for y := 0; y < spriteH; y++ {
		for x := 0; x < spriteW; x++ {
			sx := x
			if state == "climb_left" {
				sx = spriteW - 1 - x
			}
			r, g, bv, a := im.At(b.Min.X+sx*b.Dx()/spriteW, b.Min.Y+y*b.Dy()/spriteH).RGBA()
			i := ((y+43)*W + x + (W-spriteW)/2) * 4
			pixels[i] = byte(bv >> 8)
			pixels[i+1] = byte(g >> 8)
			pixels[i+2] = byte(r >> 8)
			pixels[i+3] = byte(a >> 8)
		}
	}
	if !time.Now().After(expires) && caption != "" {
		for y := 4; y < 37; y++ {
			for x := 4; x < W-4; x++ {
				i := (y*W + x) * 4
				pixels[i] = 245
				pixels[i+1] = 226
				pixels[i+2] = 212
				pixels[i+3] = 255
			}
		}
		gd("SetBkMode", mem, 1)
		gd("SetTextColor", mem, 0x00201810)
		gd("SelectObject", mem, gd("GetStockObject", 17))
		r := rect{9, 7, W - 9, 34}
		ui("DrawTextW", mem, uintptr(unsafe.Pointer(wide(caption))), ^uintptr(0), uintptr(unsafe.Pointer(&r)), 0x00008025)
		for y := 4; y < 37; y++ {
			for x := 4; x < W-4; x++ {
				pixels[(y*W+x)*4+3] = 255
			}
		}
	}
	s := size{W, H}
	origin := pt{}
	blend := uint32(0x01ff0000)
	ui("UpdateLayeredWindow", hwnd, dc, uintptr(unsafe.Pointer(&pos)), uintptr(unsafe.Pointer(&s)), mem, uintptr(unsafe.Pointer(&origin)), 0, uintptr(unsafe.Pointer(&blend)), 2)
}
func beginClimb(h uintptr) {
	if _, ok := validWindow(h); !ok {
		h = 0
	}
	perch = h
	climb = true
	state = "climb"
	perchRect, _ = validWindow(h)
	if h == 0 {
		targetX = area.L - 30
	} else {
		targetX = perchRect.L - W/2 + 35
	}
	say("Tepaga chiqamiz!")
}
func settle() {
	flying = false
	climb = false
	perch = 0
	state = "idle"
	next = time.Now().Add(2 * time.Second)
}
func tick() {
	ticks++
	now := time.Now()
	if bridgeEnabled && ticks%25 == 0 {
		if home, err := os.UserHomeDir(); err == nil {
			if e, ok := bridge(filepath.Join(home, ".bolam-bridge", "event.json"), lastBridge, now); ok {
				lastBridge = e.ID
				say(e.Text)
			}
		}
	}
	if !hideUntil.IsZero() {
		if now.Before(hideUntil) {
			return
		}
		hideUntil = time.Time{}
		ui("ShowWindow", hwnd, 8)
	}
	if dragging {
		paint()
		return
	}
	if flying {
		pos.X += int32(vx * .04)
		pos.Y += int32(vy * .04)
		vy += 34
		vx *= .99
		if pos.X > area.R {
			pos.X = area.L - W + 20
			say("Mana, qaytdim!")
		} else if pos.X < area.L-W {
			pos.X = area.R - 20
			say("Mana, qaytdim!")
		}
		if pos.Y < area.T-H {
			pos.Y = area.T + 20
			vy = 80
			say("Mana, qaytdim!")
		}
		if pos.Y >= floor() && vy > 0 {
			pos.Y = floor()
			pos.X = clamp(pos.X, area.L, area.R-W)
			settle()
		}
		paint()
		return
	}
	if climb {
		if perch != 0 {
			r, ok := validWindow(perch)
			if !ok {
				settle()
				paint()
				return
			}
			perchRect = r
			targetX = r.L - W/2 + 35
		}
		if abs(pos.X-targetX) > 4 {
			if pos.X < targetX {
				pos.X += 4
				state = "right"
			} else {
				pos.X -= 4
				state = "left"
			}
		} else {
			state = "climb"
			goal := area.T + 8
			if perch != 0 {
				goal = perchRect.T - H + 16
			}
			pos.Y -= 4
			if pos.Y <= goal {
				climb = false
				state = "sit"
				next = now.Add(7 * time.Second)
			}
		}
		paint()
		return
	}
	if state == "sit" && perch != 0 {
		r, ok := validWindow(perch)
		if ok {
			pos.X += r.L - perchRect.L
			pos.Y += r.T - perchRect.T
			perchRect = r
		} else {
			settle()
		}
	}
	if behavior != 2 && now.After(next) {
		next = now.Add(4 * time.Second)
		if state == "sit" {
			settle()
			flying = true
			vx = 30
			vy = 0
			state = "jump"
		} else if behavior == 0 && rand.Intn(4) == 0 {
			h := ui("GetForegroundWindow")
			if _, ok := validWindow(h); ok {
				beginClimb(h)
			} else {
				beginClimb(0)
			}
		} else {
			targetX = area.L + int32(rand.Intn(int(area.R-area.L-W+1)))
			state = "right"
			if targetX < pos.X {
				state = "left"
			}
		}
	}
	if state == "right" || state == "left" {
		pos.Y = floor()
		if abs(pos.X-targetX) <= 4 {
			state = "idle"
		} else if pos.X < targetX {
			pos.X += 4
			state = "right"
		} else {
			pos.X -= 4
			state = "left"
		}
	}
	if ticks%1500 == 0 {
		say(choose(affection))
	}
	paint()
}
func abs(x int32) int32 {
	if x < 0 {
		return -x
	}
	return x
}
func menu() {
	m := ui("CreatePopupMenu")
	labels := []string{"Erkatoy (odatiy)", "Sho‘x hazilkash", "Jahldor hazil (ixtiyoriy)", "Lug‘at faylini tahrirlash", "Avtomatik sarguzasht", "Ekran bo‘ylab yurish", "Joyida turish", "Oynaga tirmashish", "Sakrash", "5 daqiqaga yashirish", "Chiqish", "JARVIS bridge: yoqish/o‘chirish", "JARVIS yo‘lini sozlash", "JARVIS’ni ochish"}
	for i, s := range labels {
		flags := uintptr(0)
		if i == mode {
			flags = 8
		}
		ui("AppendMenuW", m, flags, uintptr(i+1), uintptr(unsafe.Pointer(wide(s))))
	}
	p := cursor()
	c := ui("TrackPopupMenu", m, 0x100|0x2, uintptr(p.X), uintptr(p.Y), 0, hwnd, 0)
	ui("DestroyMenu", m)
	switch c {
	case 1, 2, 3:
		mode = int(c) - 1
		say(modes[mode])
	case 4:
		path := configPath()
		if path != "" {
			os.MkdirAll(filepath.Dir(path), 0700)
			if _, e := os.Stat(path); os.IsNotExist(e) {
				os.WriteFile(path, []byte("# Faqat ixtiyoriy hazillar, har satrda bitta.\n"+strings.Join(roast, "\n")+"\n"), 0600)
			}
			exec.Command("notepad.exe", path).Start()
		}
	case 5:
		behavior = 0
		settle()
	case 6:
		behavior = 1
		settle()
	case 7:
		behavior = 2
		settle()
	case 8:
		beginClimb(ui("GetForegroundWindow"))
	case 9:
		flying = true
		vy = -380
		vx = 90
		state = "jump"
	case 10:
		hideUntil = time.Now().Add(5 * time.Minute)
		ui("ShowWindow", hwnd, 0)
	case 11:
		ui("DestroyWindow", hwnd)
	case 12:
		bridgeEnabled = !bridgeEnabled
		if bridgeEnabled {
			say("JARVIS xabarlarini qabul qilish yoqildi")
		} else {
			say("JARVIS bridge o‘chirildi")
		}
	case 13:
		p := filepath.Join(filepath.Dir(configPath()), "jarvis-path.txt")
		if configPath() != "" {
			os.MkdirAll(filepath.Dir(p), 0700)
			if _, err := os.Stat(p); os.IsNotExist(err) {
				os.WriteFile(p, []byte("# JARVIS .exe faylining to‘liq yo‘li, bitta satrda\n"), 0600)
			}
			exec.Command("notepad.exe", p).Start()
		}
	case 14:
		base := configPath()
		if base != "" {
			b, err := os.ReadFile(filepath.Join(filepath.Dir(base), "jarvis-path.txt"))
			path := strings.TrimSpace(string(b))
			if err == nil && len(b) < 2048 && filepath.IsAbs(path) && strings.EqualFold(filepath.Ext(path), ".exe") {
				if st, e := os.Stat(path); e == nil && st.Mode().IsRegular() {
					if exec.Command(path).Start() == nil {
						say("JARVIS ochildi")
						return
					}
				}
			}
		}
		say("JARVIS yo‘lini menyudan sozlang")
	}
}
func wnd(h uintptr, m uint32, w, l uintptr) uintptr {
	switch m {
	case 0x113:
		tick()
		return 0
	case 0x201:
		dragging = true
		drag0 = cursor()
		last = drag0
		origin = pos
		dragAt = time.Now()
		settle()
		ui("SetCapture", h)
		return 0
	case 0x200:
		if dragging {
			p := cursor()
			last = p
			pos.X = origin.X + p.X - drag0.X
			pos.Y = origin.Y + p.Y - drag0.Y
			state = "jump"
			paint()
		}
		return 0
	case 0x202:
		if dragging {
			dragging = false
			ui("ReleaseCapture")
			p := cursor()
			dx, dy := float64(p.X-drag0.X), float64(p.Y-drag0.Y)
			dur := math.Max(.05, time.Since(dragAt).Seconds())
			if math.Hypot(dx, dy) > 8 {
				flying = true
				vx = math.Max(-1550, math.Min(1550, dx/dur))
				vy = math.Max(-1550, math.Min(1550, dy/dur))
				state = "jump"
				if rand.Intn(100) < 35 {
					say(grumpy(mode, configPath()))
				} else {
					say("Voy, uchyapman!")
				}
			} else {
				state = "wave"
				say(choose(affection))
				next = time.Now().Add(3 * time.Second)
			}
		}
		return 0
	case 0x205:
		menu()
		return 0
	case 2:
		ui("PostQuitMessage", 0)
		return 0
	}
	return ui("DefWindowProcW", h, uintptr(m), w, l)
}
func main() {
	runtime.LockOSThread()
	var e error
	frames, e = atlas()
	if e != nil {
		return
	}
	work()
	pos = pt{area.R - W - 12, floor()}
	i := call(k, "GetModuleHandleW", 0)
	cls := wide("BolamDesktopPet")
	c := wndclass{Size: uint32(unsafe.Sizeof(wndclass{})), Proc: syscall.NewCallback(wnd), Instance: i, Cursor: ui("LoadCursorW", 0, 32512), Class: cls}
	if ui("RegisterClassExW", uintptr(unsafe.Pointer(&c))) == 0 {
		return
	}
	hwnd = ui("CreateWindowExW", 0x08080088, uintptr(unsafe.Pointer(cls)), uintptr(unsafe.Pointer(wide("Bolam Desktop Pet"))), 0x80000000, uintptr(pos.X), uintptr(pos.Y), W, H, 0, 0, i, 0)
	if hwnd == 0 {
		return
	}
	dc = ui("GetDC", 0)
	mem = gd("CreateCompatibleDC", dc)
	b := bmi{Size: 40, Width: W, Height: -H, Planes: 1, BitCount: 32}
	var p uintptr
	bitmap = gd("CreateDIBSection", mem, uintptr(unsafe.Pointer(&b)), 0, uintptr(unsafe.Pointer(&p)), 0, 0)
	if bitmap == 0 || p == 0 {
		return
	}
	pixels = unsafe.Slice((*byte)(unsafe.Pointer(p)), W*H*4)
	old = gd("SelectObject", mem, bitmap)
	ui("ShowWindow", hwnd, 8)
	paint()
	ui("SetTimer", hwnd, 1, 40, 0)
	var m msg
	for int32(ui("GetMessageW", uintptr(unsafe.Pointer(&m)), 0, 0, 0)) > 0 {
		ui("TranslateMessage", uintptr(unsafe.Pointer(&m)))
		ui("DispatchMessageW", uintptr(unsafe.Pointer(&m)))
	}
	gd("SelectObject", mem, old)
	gd("DeleteObject", bitmap)
	gd("DeleteDC", mem)
	ui("ReleaseDC", 0, dc)
}
