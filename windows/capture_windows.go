//go:build windows && amd64

package main

import (
	"context"
	"errors"
	"runtime"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

type waveFormat struct {
	Format, Channels     uint16
	Samples, BytesPerSec uint32
	Align, Bits, Extra   uint16
}
type waveHeader struct {
	Data           uintptr
	Size, Written  uint32
	User           uintptr
	Flags, Loops   uint32
	Next, Reserved uintptr
}
type block struct {
	at   time.Time
	tag  uint64
	pcm  []int16
	late int
}
type signal struct {
	kind, info        string
	id, tag           uint64
	key               choice
	meter, peak, late int
	posted            time.Time
}
type feed = func(signal)

var winmm = syscall.NewLazyDLL("winmm.dll")

//go:uintptrescapes
func mm(name string, args ...uintptr) uintptr { n, _, _ := winmm.NewProc(name).Call(args...); return n }

// A dedicated reader owns every WinMM handle and pinned capture buffer.
// This is entered only after a visible microphone switch click, never on start.
func capture(ctx context.Context, epoch *atomic.Uint64, out chan<- block, started func()) error {
	if ctx.Err() != nil {
		return nil
	}
	const count = 12
	var handle uintptr
	fmt := waveFormat{1, 1, rate, rate * 2, 2, 16, 0}
	if mm("waveInOpen", uintptr(unsafe.Pointer(&handle)), 0xffffffff, uintptr(unsafe.Pointer(&fmt)), 0, 0, 0) != 0 {
		return errors.New("Mikrofon ochilmadi. Windows ovoz sozlamalarini tekshiring.")
	}
	headers := new([count]waveHeader)
	samples := new([count][2000]int16)
	var pins runtime.Pinner
	pins.Pin(&headers[0])
	pins.Pin(&samples[0][0])
	defer pins.Unpin()
	size := unsafe.Sizeof(headers[0])
	prepared := 0
	defer func() {
		mm("waveInStop", handle)
		mm("waveInReset", handle)
		for i := 0; i < prepared; i++ {
			mm("waveInUnprepareHeader", handle, uintptr(unsafe.Pointer(&headers[i])), size)
		}
		mm("waveInClose", handle)
		runtime.KeepAlive(samples)
		runtime.KeepAlive(headers)
	}()
	for i := 0; i < count; i++ {
		h := &headers[i]
		h.Size = 4000
		h.Data = uintptr(unsafe.Pointer(&samples[i][0]))
		p := uintptr(unsafe.Pointer(h))
		if mm("waveInPrepareHeader", handle, p, size) != 0 {
			return errors.New("Mikrofon buferiga ulanib bo‘lmadi.")
		}
		prepared++
		if mm("waveInAddBuffer", handle, p, size) != 0 {
			return errors.New("Audio navbati ishga tushmadi.")
		}
	}
	if ctx.Err() != nil {
		return nil
	}
	if mm("waveInStart", handle) != 0 {
		return errors.New("Tinglash boshlanmadi.")
	}
	last := time.Now()
	idx, late := 0, 0
	first := true
	prev := epoch.Load()
	tick := time.NewTicker(12 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case <-ctx.Done():
			return nil
		case <-tick.C:
		}
		if time.Since(last) > 3500*time.Millisecond {
			return errors.New("Ovoz oqimi uzildi. Mikrofon o‘chirildi.")
		}
		if atomic.LoadUint32(&headers[(idx+count-1)%count].Flags)&1 != 0 {
			return errors.New("Audio buferi to‘ldi. Qayta yoqing.")
		}
		for atomic.LoadUint32(&headers[idx].Flags)&1 != 0 {
			h := &headers[idx]
			n := int(h.Written)
			if n < 2 || n > 4000 || n%2 != 0 {
				return errors.New("Noto‘g‘ri ovoz bloki.")
			}
			now := time.Now()
			if now.Sub(last) > 650*time.Millisecond {
				late++
			}
			last = now
			tag := epoch.Load()
			buf := append([]int16(nil), samples[idx][:n/2]...)
			h.Written = 0
			if mm("waveInAddBuffer", handle, uintptr(unsafe.Pointer(h)), size) != 0 {
				return errors.New("Mikrofon uzildi.")
			}
			idx = (idx + 1) % count
			if ctx.Err() != nil {
				return nil
			}
			if tag != prev {
				prev = tag
				continue
			}
			if first {
				started()
				first = false
			}
			select {
			case out <- block{now, tag, buf, late}:
			default:
				return errors.New("Ovoz kechikdi. Qayta yoqing.")
			}
		}
	}
}
func transcript(r result) string {
	avg := 0.
	if len(r.Result) == 0 {
		return ""
	}
	for _, w := range r.Result {
		if !(w.Conf >= 0 && w.Conf <= 1) {
			return ""
		}
		avg += w.Conf
	}
	if avg/float64(len(r.Result)) < .5 {
		return ""
	}
	return r.Text
}
func listen(ctx context.Context, r *recognizer, epoch *atomic.Uint64, send feed) error {
	child, cancel := context.WithCancel(ctx)
	audio := make(chan block, 20)
	ended := make(chan error, 1)
	finished := make(chan struct{})
	go func() {
		defer close(finished)
		err := capture(child, epoch, audio, func() { send(signal{kind: "ready"}) })
		ended <- err
	}()
	defer func() { cancel(); <-finished }()
	var turns gate
	var current uint64
	for {
		select {
		case <-ctx.Done():
			return nil
		case err := <-ended:
			return err
		case b := <-audio:
			if child.Err() != nil {
				return nil
			}
			if b.tag != epoch.Load() {
				continue
			}
			if time.Since(b.at) > 2500*time.Millisecond {
				return errors.New("Tahlil kechikdi. Mikrofon o‘chirildi.")
			}
			if b.tag != current {
				current = b.tag
				turns = gate{}
			}
			level, peak := rms(b.pcm)
			send(signal{kind: "meter", meter: int(level), peak: peak, late: b.late})
			for _, packet := range turns.feed(b.pcm) {
				if len(packet) == 0 {
					send(signal{kind: "warning", tag: b.tag, info: "Uzun tovush rad etildi. Qisqa va ravon gapiring."})
					continue
				}
				free := b.tag&1 == 1
				res, err := r.decode(packet, free)
				if err != nil {
					return err
				}
				if child.Err() != nil {
					return nil
				}
				select {
				case err := <-ended:
					return err
				default:
				}
				if epoch.Load() != b.tag {
					break
				}
				if time.Since(b.at) > 2500*time.Millisecond {
					return errors.New("Buyruq kechikdi. Mikrofon o‘chirildi.")
				}
				var c choice
				if free {
					c = classify(res, float64(len(packet))/rate)
					switch c.Key {
					case "stop", "cancel", "finish", "period", "comma", "question", "undo_word", "restart_text":
						send(signal{kind: "choice", tag: b.tag, key: c, posted: b.at})
					default:
						send(signal{kind: "draft", tag: b.tag, info: transcript(res), posted: b.at})
					}
				} else {
					c, err = commandDecision(res, len(packet), func() (result, error) { return r.decode(packet[rate/5:], false) })
					if err != nil {
						return err
					}
					if child.Err() != nil {
						return nil
					}
					if epoch.Load() != b.tag {
						break
					}
					select {
					case err := <-ended:
						return err
					default:
					}
					send(signal{kind: "choice", tag: b.tag, key: c, posted: b.at})
				}
			}
		}
	}
}
