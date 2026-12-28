//go:build windows && amd64

package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"unsafe"
)

//go:embed runtime.zip
var runtimeZIP []byte
var kernel = syscall.NewLazyDLL("kernel32.dll")

func u16(s string) *uint16 {
	p, e := syscall.UTF16PtrFromString(s)
	if e != nil {
		return nil
	}
	return p
}
func ptr(p *uint16) uintptr { return uintptr(unsafe.Pointer(p)) }
func unpack() (string, error) {
	r, e := zip.NewReader(bytes.NewReader(runtimeZIP), int64(len(runtimeZIP)))
	if e != nil {
		return "", e
	}
	dir, e := os.MkdirTemp("", "Marjona-")
	if e != nil {
		return "", e
	}
	ok := false
	defer func() {
		if !ok {
			os.RemoveAll(dir)
		}
	}()
	total := uint64(0)
	for _, f := range r.File {
		if !fs.ValidPath(f.Name) || strings.ContainsAny(f.Name, ":\\") || !f.Mode().IsRegular() || f.UncompressedSize64 > 64000000 {
			return "", errors.New("Paketdagi yo‘l xavfsiz emas.")
		}
		total += f.UncompressedSize64
		if total > 195000000 {
			return "", errors.New("Paket hajmi mos emas.")
		}
		dest := filepath.Join(dir, filepath.FromSlash(f.Name))
		if e = os.MkdirAll(filepath.Dir(dest), 0700); e != nil {
			return "", e
		}
		input, e := f.Open()
		if e != nil {
			return "", e
		}
		output, e := os.OpenFile(dest, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if e != nil {
			input.Close()
			return "", e
		}
		n, copyErr := io.Copy(output, input)
		err1 := output.Close()
		err2 := input.Close()
		if copyErr != nil || err1 != nil || err2 != nil || uint64(n) != f.UncompressedSize64 {
			return "", errors.New("Paket butunligini tekshiring.")
		}
	}
	ok = true
	return dir, nil
}

type recognizer struct {
	dir   string
	dll   syscall.Handle
	model uintptr
	procs map[string]uintptr
}

//go:uintptrescapes
func (r *recognizer) call(fn string, args ...uintptr) uintptr {
	a, _, _ := syscall.SyscallN(r.procs[fn], args...)
	return a
}
func (r *recognizer) close() {
	if r.model != 0 {
		r.call("model_free", r.model)
		r.model = 0
	}
	if r.dll != 0 {
		syscall.FreeLibrary(r.dll)
		r.dll = 0
	}
}
func openModel(dir string) (*recognizer, error) {
	path := u16(filepath.Join(dir, "libvosk.dll"))
	// The runtime can load only packaged dependencies and Windows system DLLs.
	h, _, e := kernel.NewProc("LoadLibraryExW").Call(uintptr(unsafe.Pointer(path)), 0, 0x900)
	if h == 0 {
		return nil, fmt.Errorf("Vosk yuklanmadi (%v)", e)
	}
	r := &recognizer{dir: dir, dll: syscall.Handle(h), procs: map[string]uintptr{}}
	for _, name := range []string{"set_log_level", "model_new", "model_free", "recognizer_new", "recognizer_new_grm", "recognizer_set_words", "recognizer_accept_waveform", "recognizer_final_result", "recognizer_free"} {
		p, err := syscall.GetProcAddress(r.dll, "vosk_"+name)
		if err != nil {
			r.close()
			return nil, errors.New("Vosk API mos emas.")
		}
		r.procs[name] = p
	}
	r.call("set_log_level", uintptr(0xffffffff))
	// The native library may not parse Unicode Windows path strings.
	// A process-private working folder lets Vosk use only relative ASCII paths.
	if err := os.Chdir(dir); err != nil {
		r.close()
		return nil, err
	}
	m := []byte("model\x00")
	r.model = r.call("model_new", uintptr(unsafe.Pointer(&m[0])))
	runtime.KeepAlive(m)
	if r.model == 0 {
		r.close()
		return nil, errors.New("O‘zbekcha model ochilmadi.")
	}
	return r, nil
}
func (r *recognizer) decode(samples []int16, free bool) (result, error) {
	if len(samples) == 0 || len(samples) > rate*8 {
		return result{}, errors.New("Nutq bo‘lagi haddan uzun.")
	}
	var rec uintptr
	// Windows x64 places the sample-rate float in the second XMM register.
	sr := uintptr(math.Float32bits(float32(rate)))
	if free {
		rec = r.call("recognizer_new", r.model, sr)
	} else {
		g := append([]byte(grammar()), 0)
		rec = r.call("recognizer_new_grm", r.model, sr, uintptr(unsafe.Pointer(&g[0])))
		runtime.KeepAlive(g)
	}
	if rec == 0 {
		return result{}, errors.New("Tanish tizimi ishga tushmadi.")
	}
	defer r.call("recognizer_free", rec)
	r.call("recognizer_set_words", rec, 1)
	code := r.call("recognizer_accept_waveform", rec, uintptr(unsafe.Pointer(&samples[0])), uintptr(len(samples)*2))
	runtime.KeepAlive(samples)
	if int32(code) < 0 {
		return result{}, errors.New("Vosk ovozni tahlil qila olmadi.")
	}
	p := r.call("recognizer_final_result", rec)
	if p == 0 {
		return result{}, errors.New("Vosk natijasi kelmadi.")
	}
	// Result belongs to this recognizer. Copy before releasing it.
	n, _, _ := kernel.NewProc("lstrlenA").Call(p)
	if n == 0 || n > 256*1024 {
		return result{}, errors.New("Vosk natijasi noto‘g‘ri.")
	}
	out := make([]byte, n)
	kernel.NewProc("RtlMoveMemory").Call(uintptr(unsafe.Pointer(&out[0])), p, n)
	var obj result
	err := json.Unmarshal(out, &obj)
	return obj, err
}
func (r *recognizer) demo() (choice, error) {
	b, e := os.ReadFile(filepath.Join(r.dir, "demo-uz.wav"))
	if e != nil {
		return choice{}, e
	}
	pcm, e := readWAV(b)
	if e != nil {
		return choice{}, e
	}
	packets := new(gate).feed(append(pcm, make([]int16, rate)...))
	if len(packets) != 1 || packets[0] == nil {
		return choice{}, errors.New("Namuna chegarasi noto‘g‘ri.")
	}
	res, e := r.decode(packets[0], false)
	if e != nil {
		return choice{}, e
	}
	c := classify(res, float64(len(packets[0]))/rate)
	if c.Key != "calculator" || !c.Auto {
		return c, errors.New("Sun’iy gap tanilmadi.")
	}
	return c, nil
}
