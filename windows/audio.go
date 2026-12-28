package main

import (
	"encoding/binary"
	"errors"
	"math"
	"sort"
)

const rate = 16000
const hop = 320 // 20 ms, 16-bit mono
const pad = 4800
const silence = 43
const maxSpeech = 7 * rate

type gate struct {
	levels                     []float64
	pending, tail, active      []int16
	start, last, quiet, voiced int
	high, sum                  float64
	discard                    bool
}

func abs(x int16) int {
	v := int(x)
	if v < 0 {
		return -v
	}
	return v
}
func rms(data []int16) (float64, int) {
	total, peak := 0., 0
	for _, v := range data {
		x := float64(v)
		total += x * x
		if a := abs(v); a > peak {
			peak = a
		}
	}
	return math.Sqrt(total / float64(max(len(data), 1))), peak
}
func suffix(d []int16, n int) []int16 { return d[max(0, len(d)-n):] }
func (g *gate) resetFrame() {
	g.active = nil
	g.start = 0
	g.last = 0
	g.quiet = 0
	g.voiced = 0
	g.high = 0
	g.sum = 0
	g.discard = false
}

// One detection result per completed phrase. Nil denotes a hard guard.
// We do not dispatch partial speech or infer a missing action verb.
func (g *gate) feed(input []int16) (done [][]int16) {
	block := append(g.pending, input...)
	g.pending = nil
	for len(block) >= hop {
		part := block[:hop]
		block = block[hop:]
		level, peak := rms(part)
		calibrate := len(g.levels) == 15
		floor := 0.
		if len(g.levels) >= 15 {
			var ordered [125]float64
			n := copy(ordered[:], g.levels)
			sort.Float64s(ordered[:n])
			floor = ordered[n/10]
		}
		if len(g.levels) == 125 {
			copy(g.levels, g.levels[1:])
			g.levels = g.levels[:124]
		}
		g.levels = append(g.levels, level)
		limit := max(42., min(16000., floor*1.6))
		speech := level >= limit && peak >= 320
		if calibrate && len(g.active) != 0 && !speech && g.high < limit && level >= floor*.75 {
			g.tail = append([]int16(nil), suffix(append(g.active, part...), pad)...)
			g.resetFrame()
			continue
		}
		if len(g.active) == 0 && !g.discard {
			if !speech {
				g.tail = suffix(append(g.tail, part...), pad)
				continue
			}
			g.active = append(g.active, g.tail...)
			g.tail = nil
			for i, v := range part {
				if abs(v) >= 320 {
					g.start = len(g.active) + i
					break
				}
			}
		}
		if speech {
			g.quiet = 0
			g.sum = 0
		} else {
			g.quiet++
			g.sum += level
		}
		if !g.discard {
			g.active = append(g.active, part...)
			if speech {
				for j := len(part) - 1; j >= 0; j-- {
					if abs(part[j]) >= 160 {
						g.last = len(g.active) - len(part) + j + 1
						break
					}
				}
				g.voiced++
				g.high = max(g.high, level)
			}
			if g.last-g.start > maxSpeech {
				g.discard = true
				g.active = nil
				done = append(done, nil)
			}
		}
		if g.quiet >= silence {
			if !g.discard && g.voiced >= 5 {
				if g.high < 1.6*g.sum/float64(g.quiet) {
					if g.voiced >= silence {
						done = append(done, nil)
					}
				} else {
					b := make([]int16, max(0, pad-g.start))
					b = append(b, g.active[max(0, g.start-pad):min(g.last+pad, len(g.active))]...)
					done = append(done, b)
				}
			}
			g.tail = append([]int16(nil), suffix(g.active, pad)...)
			g.resetFrame()
		}
	}
	g.pending = append(g.pending, block...)
	return
}
func readWAV(b []byte) ([]int16, error) {
	bad := errors.New("16 kHz / 16-bit mono WAV kerak.")
	if len(b) < 44 || string(b[:4]) != "RIFF" || string(b[8:12]) != "WAVE" {
		return nil, bad
	}
	u := binary.LittleEndian
	format := false
	for pos := 12; pos+8 <= len(b); {
		name := string(b[pos : pos+4])
		n := int(u.Uint32(b[pos+4 : pos+8]))
		pos += 8
		if n < 0 || n > len(b)-pos {
			return nil, bad
		}
		x := b[pos : pos+n]
		pos += n + n%2
		if name == "fmt " {
			format = n >= 16 && u.Uint16(x) == 1 && u.Uint16(x[2:]) == 1 && u.Uint32(x[4:]) == rate && u.Uint16(x[14:]) == 16
		}
		if name == "data" && format && len(x)%2 == 0 && len(x) <= rate*20 {
			pcm := make([]int16, n/2)
			for i := range pcm {
				pcm[i] = int16(u.Uint16(x[2*i:]))
			}
			return pcm, nil
		}
	}
	return nil, bad
}
