#!/usr/bin/env python3
"""Makes PokéHub's menu sounds and its background music (an original, calm loop) into app/assets/sounds/.

Everything is synthesised here from sine waves: nothing is downloaded or sampled. 22050 Hz, mono, 16-bit WAV.
    python3 tools/make_sounds.py
"""
import array
import math
import os
import random
import wave

RATE = 22050
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "assets", "sounds")
TAU = 2 * math.pi


def note(n):
    """Frequency of a MIDI note number."""
    return 440.0 * 2 ** ((n - 69) / 12)


def write(name, samples, peak):
    m = max(1e-9, max(abs(s) for s in samples))
    k = peak * 32767 / m
    data = array.array("h", (int(max(-32767, min(32767, s * k))) for s in samples))
    os.makedirs(OUT, exist_ok=True)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    print("%-7s %5.2f s" % (name, len(samples) / RATE))


def add_tone(buf, start, freq, dur, amp, attack=0.004, tau=0.2, harm=(1.0, 0.25, 0.06), wrap=False):
    """A soft bell / electric-piano tone: a few harmonics, quick attack, exponential decay."""
    n = int(dur * RATE)
    s0 = int(start * RATE)
    size = len(buf)
    a_n = max(1, int(attack * RATE))
    for i in range(n):
        t = i / RATE
        env = (i / a_n if i < a_n else 1.0) * math.exp(-t / tau)
        if env < 1e-4 and i > a_n:
            break
        v = 0.0
        for h, ha in enumerate(harm, 1):
            v += ha * math.sin(TAU * freq * h * t)
        j = s0 + i
        if wrap:
            j %= size
        elif j >= size:
            break
        buf[j] += amp * env * v


# ------------------------------------------------------------------ menu sounds

def sfx():
    def make(notes, total, peak=0.32):
        buf = [0.0] * int(total * RATE)
        for start, n, dur, tau in notes:
            add_tone(buf, start, note(n), dur, 1.0, tau=tau, harm=(1.0, 0.18, 0.04))
        fade = int(0.01 * RATE)                       # no click at the end
        for i in range(fade):
            buf[-1 - i] *= i / fade
        return buf, peak

    sounds = {
        "move":   make([(0, 96, 0.05, 0.012)], 0.06, 0.16),                           # a light tick
        "tab":    make([(0, 84, 0.08, 0.03), (0.045, 91, 0.09, 0.035)], 0.14, 0.24),
        "open":   make([(0, 79, 0.1, 0.04), (0.06, 86, 0.14, 0.06)], 0.2),
        "back":   make([(0, 86, 0.1, 0.04), (0.06, 79, 0.14, 0.06)], 0.2),
        "ok":     make([(0, 91, 0.25, 0.09)], 0.26, 0.26),
        "launch": make([(0, 74, 0.2, 0.08), (0.07, 78, 0.2, 0.08), (0.14, 81, 0.2, 0.08),
                        (0.21, 86, 0.45, 0.16)], 0.62, 0.36),
    }
    for name, (buf, peak) in sounds.items():
        write(name, buf, peak)


# ------------------------------------------------------------------ background music
# 84 BPM, 8 bars in D major, loops seamlessly: every tail that runs past the end goes on at the start.

BPM = 84
BEAT = 60 / BPM
CHORDS = [                    # one bar each: chord tones as MIDI notes (the lowest is the root)
    (50, 54, 57, 61),         # Dmaj7
    (47, 50, 54, 57),         # Bm7
    (43, 47, 50, 54),         # Gmaj7
    (45, 49, 52, 54),         # A6
    (50, 54, 57, 61),         # Dmaj7
    (42, 45, 49, 52),         # F#m7
    (43, 47, 50, 54),         # Gmaj7
    (45, 50, 52, 55),         # A7sus4
]
ARP = [0, 1, 2, 3, 2, 1, 2, 3]          # eighth notes over the chord, an octave and a half up
MELODY = [                              # (bar, beat, MIDI note, beats): a slow line on top
    (0, 0, 78, 3), (0, 3, 76, 1), (1, 0, 74, 2), (1, 2, 73, 2),
    (2, 0, 71, 3), (2, 3, 74, 1), (3, 0, 73, 4),
    (4, 0, 78, 2), (4, 2, 81, 2), (5, 0, 80, 3), (5, 3, 76, 1),
    (6, 0, 78, 2), (6, 2, 74, 2), (7, 0, 76, 4),
]


def music():
    bars = len(CHORDS)
    size = int(bars * 4 * BEAT * RATE)
    buf = [0.0] * size
    rnd = random.Random(7)
    for b, chord in enumerate(CHORDS):
        t0 = b * 4 * BEAT
        root = chord[0]
        add_tone(buf, t0, note(root - 12), 3.2 * BEAT, 0.34, attack=0.01, tau=0.9, harm=(1.0, 0.3), wrap=True)
        add_tone(buf, t0 + 2.5 * BEAT, note(root - 12), 1.4 * BEAT, 0.22, attack=0.01, tau=0.5, harm=(1.0, 0.3),
                 wrap=True)
        for k in range(4):                                       # a quiet pad that swells over the bar
            f = note(chord[k]) * (1 + rnd.uniform(-0.002, 0.002))
            add_tone(buf, t0, f, 4.6 * BEAT, 0.05, attack=1.1, tau=2.6, harm=(1.0, 0.1), wrap=True)
        for i, idx in enumerate(ARP):
            n = chord[idx] + 24
            vel = 0.13 if i % 2 == 0 else 0.09
            add_tone(buf, t0 + i * BEAT / 2, note(n), 1.6, vel, tau=0.32, wrap=True)
    for bar, beat, n, beats in MELODY:
        add_tone(buf, (bar * 4 + beat) * BEAT, note(n), beats * BEAT + 0.8, 0.16, attack=0.02,
                 tau=0.25 + 0.22 * beats, harm=(1.0, 0.35, 0.1, 0.03), wrap=True)
    # a soft echo, wrapping around too
    delay = int(0.75 * BEAT * RATE)
    out = buf[:]
    for _ in range(3):
        src = out[:]
        for i in range(size):
            out[(i + delay) % size] = buf[(i + delay) % size] + 0.3 * src[i]
    # gentle low-pass to round the edges
    y, a = 0.0, 0.35
    for _ in range(2):
        for i in range(size):
            y += a * (out[i] - y)
            out[i] = y
    write("music", out, 0.55)


if __name__ == "__main__":
    sfx()
    music()
