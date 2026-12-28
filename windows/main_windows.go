//go:build windows && amd64

// Windows 10/11 x64. No background launch, shell command interpreter,
// network speech service or cross-window text injection.
package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sync/atomic"
	"syscall"
	"unsafe"
)

const version = "0.3.1"

var shell = syscall.NewLazyDLL("shell32.dll")

func systemRoot() string {
	var buf [32768]uint16
	n, _, _ := kernel.NewProc("GetWindowsDirectoryW").Call(uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	if n == 0 || n >= uintptr(len(buf)) {
		return ""
	}
	return syscall.UTF16ToString(buf[:n])
}
func externalURL(target string) bool {
	if target == "" {
		return false
	}
	op, s := u16("open"), u16(target)
	if s == nil {
		return false
	}
	rc, _, _ := shell.NewProc("ShellExecuteW").Call(0, uintptr(unsafe.Pointer(op)), uintptr(unsafe.Pointer(s)), 0, 0, 1)
	return rc > 32
}
func dispatch(key, text string, h uintptr) bool {
	root := systemRoot()
	if root == "" || !filepath.IsAbs(root) {
		return false
	}
	var path string
	switch key {
	case "calculator":
		path = filepath.Join(root, "System32", "calc.exe")
	case "editor":
		path = filepath.Join(root, "System32", "notepad.exe")
	case "files":
		path = filepath.Join(root, "explorer.exe")
	case "firefox":
		return externalURL("https://www.google.com/")
	case "sound", "mute", "unmute":
		return externalURL("ms-settings:sound")
	case "settings":
		return externalURL("ms-settings:")
	case "site", "search":
		return externalURL(queryTarget(key, text))
	case "quieter", "louder":
		code := uintptr(9)
		if key == "louder" {
			code = 10
		}
		v, _, _ := user.NewProc("SendMessageW").Call(h, 0x0319, h, code<<16)
		return v != 0
	case "editor+dictate":
		return dispatch("editor", "", h)
	case "calculator+files":
		return dispatch("calculator", "", h) && dispatch("files", "", h)
	case "files+calculator":
		return dispatch("files", "", h) && dispatch("calculator", "", h)
	default:
		return false
	}
	cmd := exec.Command(path)
	cmd.Dir = root
	if cmd.Start() != nil {
		return false
	}
	_ = cmd.Process.Release()
	return true
}
func withModel(ctx context.Context, use func(*recognizer) error) (err error) {
	base, err := os.Getwd()
	if err != nil {
		return err
	}
	dir, err := unpack()
	if err != nil {
		return err
	}
	defer func() {
		if os.Chdir(base) != nil {
			_ = os.Chdir(systemRoot())
		}
		if os.RemoveAll(dir) != nil && err == nil {
			err = errors.New("Vaqtinchalik model papkasi band.")
		}
	}()
	if ctx.Err() != nil {
		return nil
	}
	model, err := openModel(dir)
	if err != nil {
		return err
	}
	defer model.close()
	if ctx.Err() != nil {
		return nil
	}
	return use(model)
}

func worker(ctx context.Context, id uint64, demo bool, ep *atomic.Uint64, ch chan<- signal) {
	push := func(s signal) {
		s.id = id
		select {
		case ch <- s:
		case <-ctx.Done():
		}
	}
	err := withModel(ctx, func(r *recognizer) error {
		if demo {
			_, e := r.demo()
			return e
		}
		return listen(ctx, r, ep, push)
	})
	var status string
	if ctx.Err() == nil {
		if err != nil {
			status = err.Error()
		} else if demo {
			status = "Sinov o‘tdi. «Yordamchi, kalkulyatorni och» tanildi. Hech qanday ilova ochilmadi."
		}
	}
	ch <- signal{id: id, kind: "done", info: status}
}

func run() int {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	// Do not search user-writable app and current folders for system DLLs.
	if ok, _, _ := kernel.NewProc("SetDefaultDllDirectories").Call(0x800); ok == 0 {
		return 2
	}
	if len(os.Args) > 1 {
		if len(os.Args) != 2 {
			return 2
		}
		switch os.Args[1] {
		case "--version":
			fmt.Println("Marjona Assistant", version)
			return 0
		case "--self-test":
			err := withModel(context.Background(), func(r *recognizer) error { _, e := r.demo(); return e })
			if err != nil {
				fmt.Fprintln(os.Stderr, err)
				return 1
			}
			fmt.Println("PASS synthetic Uzbek -> calculator (no dispatch, no microphone)")
			return 0
		default:
			return 2
		}
	}
	// Never keep two listeners in this login session. A second launch only
	// explains the existing instance and exits without changing its mic state.
	name := u16("Local\\MarjonaAssistant.0.3.1")
	guard, _, why := kernel.NewProc("CreateMutexW").Call(0, 0, uintptr(unsafe.Pointer(name)))
	if guard == 0 {
		return 5
	}
	defer syscall.CloseHandle(syscall.Handle(guard))
	if why == syscall.ERROR_ALREADY_EXISTS {
		note, title := u16("Marjona allaqachon ochiq. Ochiq oynadagi mikrofon tugmasidan foydalaning."), u16("Marjona Assistant")
		ui("MessageBoxW", 0, uintptr(unsafe.Pointer(note)), uintptr(unsafe.Pointer(title)), 0x40)
		return 0
	}
	return desktop()
}
func main() { os.Exit(run()) }
