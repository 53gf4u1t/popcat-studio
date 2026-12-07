#!/usr/bin/env python3
"""
Synthesizes the 100% original, zero-copyright Channel Audio Pack for Bob the Popcat:
  1. public/sfx/popcat_pop.wav        — Signature Popcat resonant mouth-cavity "POP!"
  2. public/bgm/playful_mischief.wav  — Universal Mood 1: Cheeky, witty, rule-bending curiosity (110 BPM, 16 bars)
  3. public/bgm/curious_wonder.wav    — Universal Mood 2: Warm, inquisitive discovery & awe (104 BPM, 16 bars)
  4. public/bgm/tense_unraveling.wav  — Universal Mood 3: Focused mystery, ticking clock & chain reactions (116 BPM, 16 bars)

All BGM tracks are mastered at 48kHz stereo with:
  - Seamless sample-accurate crossfaded loop boundaries (zero click on Remotion <Audio loop />)
  - Built-in Vocal-Pocket EQ Scoop (-6 dB across 1.1 kHz - 3.6 kHz) + 5.8 kHz silk low-pass
    so the narrator's voiceover cuts through effortlessly at all times.
"""

from pathlib import Path
import numpy as np
from scipy import signal
import soundfile as sf

SR = 48000
ROOT_DIR = Path(__file__).resolve().parent.parent
BGM_DIR = ROOT_DIR / "public" / "bgm"
SFX_DIR = ROOT_DIR / "public" / "sfx"


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


# ---------------------------------------------------------------------------
# Instrument DSP Synthesizers
# ---------------------------------------------------------------------------

def synth_karplus_pluck(freq: float, dur: float, velocity: float = 0.8, brightness: float = 0.55, rng: np.random.Generator | None = None) -> np.ndarray:
    """Physical-modeling waveguide plucked string (upright pizzicato / muted harp pluck)."""
    if rng is None:
        rng = np.random.default_rng(42)
    n_samples = int(SR * dur)
    delay_len = max(4, int(round(SR / max(30.0, freq))))
    # Warm filtered initial pluck excitation (eliminates harsh digital buzz)
    noise = rng.uniform(-1.0, 1.0, delay_len).astype(np.float64)
    b_ex, a_ex = signal.butter(2, min(0.45, (freq * (2.5 + 3.5 * brightness)) / (SR * 0.5)), btype="low")
    buf = signal.lfilter(b_ex, a_ex, noise)
    buf -= np.mean(buf)
    peak = np.max(np.abs(buf))
    if peak > 1e-6:
        buf /= peak

    out = np.zeros(n_samples, dtype=np.float64)
    # Decay factor per cycle
    feedback = min(0.9965, 0.978 + 0.017 * brightness)
    damping = 0.35 + 0.35 * (1.0 - brightness)  # 2-point lowpass mix
    prev = 0.0
    idx = 0
    for i in range(n_samples):
        val = buf[idx]
        out[i] = val
        nxt = buf[(idx + 1) % delay_len]
        filtered = (1.0 - damping) * val + damping * nxt
        # Subtle all-pass / body warmth
        prev = 0.12 * prev + 0.88 * filtered
        buf[idx] = prev * feedback
        idx = (idx + 1) % delay_len

    # Add warm woody body thump for low pizzicato notes
    t = np.arange(n_samples, dtype=np.float64) / SR
    body = 0.32 * np.sin(2.0 * np.pi * freq * t) * np.exp(-t / 0.18)
    env_tail = np.exp(-t / max(0.18, dur * 0.65))
    wave = (0.78 * out * env_tail + body) * velocity
    # Short 2.5ms fade-in / 8ms fade-out
    fi = min(int(0.0025 * SR), n_samples // 4)
    fo = min(int(0.008 * SR), n_samples // 4)
    if fi > 0:
        wave[:fi] *= np.linspace(0.0, 1.0, fi)
    if fo > 0:
        wave[-fo:] *= np.linspace(1.0, 0.0, fo)
    return wave


def synth_marimba_kalimba(freq: float, dur: float, velocity: float = 0.75, kalimba_mode: bool = False) -> np.ndarray:
    """Wooden marimba (1 : 3.98 overtone) or warm thumb-kalimba (1 : 2.92 overtone)."""
    n_samples = int(SR * dur)
    t = np.arange(n_samples, dtype=np.float64) / SR
    overtone_ratio = 2.92 if kalimba_mode else 3.98
    overtone_amp = 0.22 if kalimba_mode else 0.16

    # Soft rubber/wood mallet strike pitch drop over first 9ms
    strike_chirp = 1.0 + 0.035 * np.exp(-t / 0.007)
    phase1 = 2.0 * np.pi * freq * np.cumsum(strike_chirp) / SR
    phase2 = 2.0 * np.pi * (freq * overtone_ratio) * t
    phase3 = 2.0 * np.pi * (freq * 2.0) * t

    decay1 = 0.42 if kalimba_mode else 0.24
    decay2 = 0.09 if kalimba_mode else 0.045
    tone = (
        np.sin(phase1) * np.exp(-t / decay1)
        + 0.12 * np.sin(phase3) * np.exp(-t / (decay1 * 0.55))
        + overtone_amp * np.sin(phase2) * np.exp(-t / decay2)
    )
    attack = 1.0 - np.exp(-t / 0.0022)
    wave = tone * attack * velocity
    fo = min(int(0.012 * SR), n_samples // 4)
    if fo > 0:
        wave[-fo:] *= np.linspace(1.0, 0.0, fo)
    return wave


def synth_warm_rhodes(freqs: list[float], dur: float, velocity: float = 0.5, tremolo_hz: float = 3.2) -> tuple[np.ndarray, np.ndarray]:
    """Stereo warm electric piano (Rhodes tine + warm fundamental) with gentle stereo tremolo."""
    n_samples = int(SR * dur)
    t = np.arange(n_samples, dtype=np.float64) / SR
    chord = np.zeros(n_samples, dtype=np.float64)
    for idx, f in enumerate(freqs):
        detune = 1.0 + (idx - len(freqs) * 0.5) * 0.0007
        fc = f * detune
        # Soft FM tine modulation that decays rapidly into warm pure electric piano body
        mod_idx = 0.65 * np.exp(-t / 0.16)
        mod = mod_idx * np.sin(2.0 * np.pi * (fc * 2.0) * t)
        voice = (
            0.82 * np.sin(2.0 * np.pi * fc * t + mod) * np.exp(-t / (dur * 0.85))
            + 0.18 * np.sin(2.0 * np.pi * (fc * 3.0) * t) * np.exp(-t / 0.18)
        )
        chord += voice / max(1.0, np.sqrt(len(freqs)))

    attack = 1.0 - np.exp(-t / 0.014)
    release = np.ones(n_samples, dtype=np.float64)
    rel_n = min(int(0.06 * SR), n_samples // 3)
    if rel_n > 0:
        release[-rel_n:] = np.linspace(1.0, 0.0, rel_n)

    env = attack * release * velocity
    base = np.tanh(chord * env * 1.15) / 1.15
    # Gentle stereo auto-panning Rhodes tremolo
    pan_l = 0.86 + 0.14 * np.sin(2.0 * np.pi * tremolo_hz * t)
    pan_r = 0.86 - 0.14 * np.sin(2.0 * np.pi * tremolo_hz * t)
    return base * pan_l, base * pan_r


def synth_sub_bass(freq: float, dur: float, velocity: float = 0.75, punch: float = 0.4) -> np.ndarray:
    """Warm rounded analog-style sub-bass (clean fundamental + subtle 2nd harmonic warmth)."""
    n_samples = int(SR * dur)
    t = np.arange(n_samples, dtype=np.float64) / SR
    pitch_env = 1.0 + punch * 0.18 * np.exp(-t / 0.018)
    phase = 2.0 * np.pi * freq * np.cumsum(pitch_env) / SR
    raw = (
        0.84 * np.sin(phase)
        + 0.22 * np.sin(2.0 * phase) * np.exp(-t / (dur * 0.6))
        + 0.06 * np.sin(3.0 * phase) * np.exp(-t / 0.12)
    )
    attack = 1.0 - np.exp(-t / 0.006)
    decay = np.exp(-t / max(0.25, dur * 0.9))
    rel_n = min(int(0.025 * SR), n_samples // 4)
    wave = np.tanh(raw * attack * decay * 1.2) * velocity
    if rel_n > 0:
        wave[-rel_n:] *= np.linspace(1.0, 0.0, rel_n)
    return wave


def synth_soft_kick(velocity: float = 0.55) -> np.ndarray:
    """Warm felt-mallet lo-fi kick drum (sits below 110 Hz, never clicks over speech)."""
    dur = 0.22
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq_t = 48.0 + 78.0 * np.exp(-t / 0.022)
    phase = 2.0 * np.pi * np.cumsum(freq_t) / SR
    env = (1.0 - np.exp(-t / 0.003)) * np.exp(-t / 0.075)
    return np.sin(phase) * env * velocity


def synth_shaker(dur: float = 0.075, velocity: float = 0.22, rng: np.random.Generator | None = None) -> np.ndarray:
    """Soft brushed shaker above 4.2 kHz (adds light rhythmic air outside vocal formants)."""
    if rng is None:
        rng = np.random.default_rng(99)
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.normal(0.0, 1.0, n)
    b, a = signal.butter(2, [4200.0 / (SR * 0.5), 9500.0 / (SR * 0.5)], btype="band")
    filtered = signal.lfilter(b, a, noise)
    env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.4 * np.exp(-t / (dur * 0.55))
    return filtered * env * velocity


def synth_wood_tick(freq: float = 680.0, velocity: float = 0.24) -> np.ndarray:
    """Subtle wooden rim / clockwork tick."""
    dur = 0.045
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    tone = (
        np.sin(2.0 * np.pi * freq * t) * np.exp(-t / 0.008)
        + 0.45 * np.sin(2.0 * np.pi * (freq * 1.58) * t) * np.exp(-t / 0.0045)
    )
    env = 1.0 - np.exp(-t / 0.0008)
    return tone * env * velocity


# ---------------------------------------------------------------------------
# Mixing, Reverb, Vocal-Pocket Mastering & Seamless Loop Builder
# ---------------------------------------------------------------------------

def add_mono(mix_l: np.ndarray, mix_r: np.ndarray, start_sec: float, wave: np.ndarray, pan: float = 0.0) -> None:
    """Add a mono signal at `start_sec` with constant-power stereo pan (-1.0 left .. +1.0 right)."""
    i0 = int(round(start_sec * SR))
    if i0 >= len(mix_l) or len(wave) == 0:
        return
    if i0 < 0:
        wave = wave[-i0:]
        i0 = 0
    i1 = min(len(mix_l), i0 + len(wave))
    seg = wave[: i1 - i0]
    angle = (np.clip(pan, -1.0, 1.0) + 1.0) * (np.pi / 4.0)
    mix_l[i0:i1] += seg * np.cos(angle)
    mix_r[i0:i1] += seg * np.sin(angle)


def add_stereo(mix_l: np.ndarray, mix_r: np.ndarray, start_sec: float, wl: np.ndarray, wr: np.ndarray) -> None:
    i0 = int(round(start_sec * SR))
    if i0 >= len(mix_l):
        return
    i1 = min(len(mix_l), i0 + len(wl))
    mix_l[i0:i1] += wl[: i1 - i0]
    mix_r[i0:i1] += wr[: i1 - i0]


def apply_warm_room_reverb(l_in: np.ndarray, r_in: np.ndarray, wet: float = 0.18) -> tuple[np.ndarray, np.ndarray]:
    """Schroeder/FDN-style multi-tap warm room reflections (damped above 3.2 kHz)."""
    taps_l = [(0.023, 0.42), (0.041, 0.31), (0.067, 0.22), (0.103, 0.15), (0.149, 0.09)]
    taps_r = [(0.029, 0.42), (0.047, 0.31), (0.073, 0.22), (0.113, 0.15), (0.163, 0.09)]
    rev_l = np.zeros_like(l_in)
    rev_r = np.zeros_like(r_in)
    for d_sec, g in taps_l:
        d = int(d_sec * SR)
        if d < len(l_in):
            rev_l[d:] += l_in[:-d] * g + 0.3 * r_in[:-d] * g
    for d_sec, g in taps_r:
        d = int(d_sec * SR)
        if d < len(r_in):
            rev_r[d:] += r_in[:-d] * g + 0.3 * l_in[:-d] * g

    b_lp, a_lp = signal.butter(2, 2800.0 / (SR * 0.5), btype="low")
    b_hp, a_hp = signal.butter(2, 160.0 / (SR * 0.5), btype="high")
    rev_l = signal.lfilter(b_hp, a_hp, signal.lfilter(b_lp, a_lp, rev_l))
    rev_r = signal.lfilter(b_hp, a_hp, signal.lfilter(b_lp, a_lp, rev_r))
    return l_in * (1.0 - wet * 0.35) + rev_l * wet, r_in * (1.0 - wet * 0.35) + rev_r * wet


def master_seamless_bgm(
    raw_l: np.ndarray,
    raw_r: np.ndarray,
    loop_samples: int,
    target_rms_db: float = -16.5,
) -> np.ndarray:
    """
    Wraps reverb/release tail from [loop_samples : loop_samples + tail] smoothly into [0 : tail]
    for a mathematically click-free seamless loop, then applies the Vocal-Pocket EQ Scoop.
    """
    l_rev, r_rev = apply_warm_room_reverb(raw_l, raw_r, wet=0.20)

    out_l = l_rev[:loop_samples].copy()
    out_r = r_rev[:loop_samples].copy()
    tail_len = min(loop_samples // 2, len(l_rev) - loop_samples)
    if tail_len > 0:
        fade = np.linspace(1.0, 0.0, tail_len)
        out_l[:tail_len] += l_rev[loop_samples : loop_samples + tail_len] * fade
        out_r[:tail_len] += r_rev[loop_samples : loop_samples + tail_len] * fade

    # Vocal-Pocket Parametric Scoop: carve -5.5 dB centered at 2,100 Hz (Q=0.85) so human speech
    # (1.0 kHz - 3.5 kHz) always sits in an open acoustic pocket!
    f0 = 2100.0
    q = 0.85
    gain_db = -5.5
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2.0 * q)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * np.cos(w0)
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * np.cos(w0)
    a2 = 1.0 - alpha / A
    b_pk = np.array([b0, b1, b2]) / a0
    a_pk = np.array([1.0, a1 / a0, a2 / a0])

    # Gentle sub-32Hz rumble cut + 6.8kHz warm silk top-end roll-off
    b_hp, a_hp = signal.butter(2, 34.0 / (SR * 0.5), btype="high")
    b_lp, a_lp = signal.butter(2, 6800.0 / (SR * 0.5), btype="low")

    # Filter across circularly wrapped buffer [last 2s + full loop] so IIR filter state is 100% continuous across the loop seam!
    wrap_pre = min(loop_samples, 2 * SR)
    tiled_l = np.concatenate([out_l[-wrap_pre:], out_l])
    tiled_r = np.concatenate([out_r[-wrap_pre:], out_r])
    for b, a in [(b_hp, a_hp), (b_pk, a_pk), (b_lp, a_lp)]:
        tiled_l = signal.lfilter(b, a, tiled_l)
        tiled_r = signal.lfilter(b, a, tiled_r)
    out_l = tiled_l[wrap_pre:]
    out_r = tiled_r[wrap_pre:]

    # Normalize to consistent reference RMS (-16.5 dBFS; ShortVideo ducks this dynamically to ~-28..-21 dB)
    stereo = np.stack([out_l, out_r], axis=1)
    rms = np.sqrt(np.mean(stereo ** 2))
    target_rms = 10.0 ** (target_rms_db / 20.0)
    if rms > 1e-6:
        stereo *= target_rms / rms
    # Soft limiter at -1.5 dBFS
    stereo = np.tanh(stereo * 1.15) / 1.15 * 0.84
    return stereo.astype(np.float32)


# ---------------------------------------------------------------------------
# 1. Signature Popcat "POP!" Sound Effect
# ---------------------------------------------------------------------------

def generate_popcat_pop() -> np.ndarray:
    """
    Authentic resonant Popcat mouth-cavity 'BOP!' pop (~72ms):
    1. Brief bilabial lip-release snap (0..4ms)
    2. Rapidly opening oral-cavity Helmholtz resonance sweeping 305 Hz -> 875 Hz
       with 2nd vocal-tract formant + subtle room tail.
    """
    dur = 0.085
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR

    # Upward mouth-opening pitch chirp (classic cheek/lip pop physics)
    f0 = 305.0 + 575.0 * (1.0 - np.exp(-t / 0.0155))
    phase1 = 2.0 * np.pi * np.cumsum(f0) / SR
    phase2 = 2.0 * np.pi * np.cumsum(f0 * 2.18) / SR

    cavity_env = (np.sin(np.pi * np.clip(t / 0.058, 0.0, 1.0)) ** 0.55) * np.exp(-t / 0.026)
    cavity = (0.86 * np.sin(phase1) + 0.24 * np.sin(phase2 + 0.4)) * cavity_env

    # Tiny initial lip-release plosive click (first 3.5ms, bandpass 700..2800 Hz)
    rng = np.random.default_rng(7)
    snap_noise = rng.normal(0.0, 1.0, n)
    b_bp, a_bp = signal.butter(2, [700.0 / (SR * 0.5), 2900.0 / (SR * 0.5)], btype="band")
    snap = signal.lfilter(b_bp, a_bp, snap_noise) * np.exp(-t / 0.0024) * 0.45

    wave = cavity + snap
    # Normalize cleanly to -2.5 dBFS peak so SfxCue calibration controls exact level
    peak = np.max(np.abs(wave))
    if peak > 1e-6:
        wave = wave / peak * 0.75
    fo = int(0.008 * SR)
    wave[-fo:] *= np.linspace(1.0, 0.0, fo)
    return np.stack([wave, wave], axis=1).astype(np.float32)


# ---------------------------------------------------------------------------
# 2. Track 1: playful_mischief.wav (110 BPM, 16 bars = 34.91s)
#    Cheeky, clever, light-footed pizzicato + marimba + Rhodes groove
# ---------------------------------------------------------------------------

def build_playful_mischief() -> np.ndarray:
    bpm = 110.0
    beat_s = 60.0 / bpm
    bar_s = 4.0 * beat_s
    n_bars = 16
    loop_dur = n_bars * bar_s
    loop_samples = int(round(loop_dur * SR))
    tail_samples = int(2.5 * SR)
    mix_l = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    mix_r = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    rng = np.random.default_rng(101)

    # 16-bar progression: A section (bars 0..7) cheeky C minor/Dorian bounce -> B section (bars 8..15) playful lift
    # MIDI notes: C4=60, D4=62, Eb4=63, F4=65, G4=67, A4=69, Bb4=70, B4=71, C5=72
    prog_a = [
        (36, [60, 63, 67, 70], [72, 75, 79, 75, 74, 70, 67, 70]),  # Cm7
        (41, [60, 65, 69, 72], [72, 77, 81, 79, 77, 72, 69, 72]),  # F9 (Dorian cheeky 6th!)
        (39, [58, 63, 67, 70], [70, 75, 79, 75, 77, 75, 70, 67]),  # Ebmaj7
        (43, [59, 62, 65, 68], [67, 71, 74, 77, 79, 74, 71, 67]),  # G7b9 turnaround
    ]
    prog_b = [
        (44, [60, 63, 67, 70], [75, 79, 82, 79, 75, 72, 70, 72]),  # Abmaj7
        (38, [60, 65, 68, 72], [74, 77, 80, 77, 74, 72, 68, 72]),  # Dm7b5 / Fm6
        (43, [59, 62, 67, 71], [74, 79, 83, 79, 77, 74, 71, 67]),  # G7
        (36, [60, 63, 67, 74], [72, 75, 79, 84, 82, 79, 75, 72]),  # Cm9
    ]
    bars = prog_a + prog_a + prog_b + prog_a

    kick = synth_soft_kick(0.46)
    tick_hi = synth_wood_tick(760.0, 0.20)
    tick_lo = synth_wood_tick(540.0, 0.16)

    for b_idx, (bass_root, chord_midis, motif_midis) in enumerate(bars):
        b_start = b_idx * bar_s

        # 1. Warm off-beat Rhodes stabs (beats 1.5 and 3.5) + soft bar-start pad
        wl0, wr0 = synth_warm_rhodes([midi_to_hz(m) for m in chord_midis], bar_s * 0.45, velocity=0.28, tremolo_hz=3.0)
        add_stereo(mix_l, mix_r, b_start, wl0, wr0)
        wl1, wr1 = synth_warm_rhodes([midi_to_hz(m) for m in chord_midis], beat_s * 0.65, velocity=0.34, tremolo_hz=3.5)
        add_stereo(mix_l, mix_r, b_start + 1.5 * beat_s, wl1, wr1)
        add_stereo(mix_l, mix_r, b_start + 3.5 * beat_s, wl1 * 0.9, wr1 * 0.9)

        # 2. Walking cheeky pizzicato upright bass (quarter notes with sneaky 8th pickup)
        fifth = bass_root + 7 if bass_root + 7 <= 48 else bass_root - 5
        octv = bass_root + 12
        walk = [
            (0.0, bass_root, 0.72),
            (1.0, fifth, 0.58),
            (2.0, octv, 0.66),
            (2.75, fifth + 1, 0.42),  # chromatic sneaky approach!
            (3.0, fifth, 0.60),
        ]
        for bt, mn, vel in walk:
            t_hit = b_start + bt * beat_s
            pizz = synth_karplus_pluck(midi_to_hz(mn), beat_s * 0.85, velocity=vel * 0.55, brightness=0.35, rng=rng)
            sub = synth_sub_bass(midi_to_hz(mn), beat_s * 0.75, velocity=vel * 0.42, punch=0.35)
            add_mono(mix_l, mix_r, t_hit, pizz, pan=0.0)
            add_mono(mix_l, mix_r, t_hit, sub, pan=0.0)

        # 3. Playful staccato marimba + plucked string conversational motif (sparse, airy!)
        step_pattern = [0, 1, 3, 4, 6] if b_idx % 2 == 0 else [0, 2, 3, 5, 7]
        for s_i in step_pattern:
            mn = motif_midis[s_i]
            swing = 0.04 * beat_s if s_i % 2 == 1 else 0.0
            t_hit = b_start + s_i * 0.5 * beat_s + swing
            vel = 0.27 * rng.uniform(0.88, 1.08)
            mar = synth_marimba_kalimba(midi_to_hz(mn), beat_s * 0.48, velocity=vel, kalimba_mode=False)
            plk = synth_karplus_pluck(midi_to_hz(mn - 12), beat_s * 0.45, velocity=vel * 0.42, brightness=0.56, rng=rng)
            pan = 0.28 * np.sin(s_i * 1.3 + b_idx)
            add_mono(mix_l, mix_r, t_hit, mar, pan=pan)
            add_mono(mix_l, mix_r, t_hit, plk, pan=-pan * 0.7)

        # 4. Light groove: soft felt kick on 0 & 2.5, wood-tick on 1 & 3, brushed shaker 8ths
        add_mono(mix_l, mix_r, b_start + 0.0 * beat_s, kick, pan=0.0)
        add_mono(mix_l, mix_r, b_start + 2.5 * beat_s, kick * 0.82, pan=0.0)
        add_mono(mix_l, mix_r, b_start + 1.0 * beat_s, tick_hi, pan=-0.18)
        add_mono(mix_l, mix_r, b_start + 3.0 * beat_s, tick_lo, pan=0.18)
        for eighth in range(8):
            swing = 0.035 * beat_s if eighth % 2 == 1 else 0.0
            shk = synth_shaker(0.065, velocity=0.14 if eighth % 2 == 0 else 0.09, rng=rng)
            add_mono(mix_l, mix_r, b_start + eighth * 0.5 * beat_s + swing, shk, pan=0.22 if eighth % 2 else -0.22)

    return master_seamless_bgm(mix_l, mix_r, loop_samples, target_rms_db=-16.5)


# ---------------------------------------------------------------------------
# 3. Track 2: curious_wonder.wav (104 BPM, 16 bars = 36.92s)
#    Warm, inquisitive Major-9 / Lydian kalimba + Rhodes discovery bed
# ---------------------------------------------------------------------------

def build_curious_wonder() -> np.ndarray:
    bpm = 104.0
    beat_s = 60.0 / bpm
    bar_s = 4.0 * beat_s
    n_bars = 16
    loop_dur = n_bars * bar_s
    loop_samples = int(round(loop_dur * SR))
    tail_samples = int(2.8 * SR)
    mix_l = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    mix_r = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    rng = np.random.default_rng(202)

    # Warm uplifting science/wonder progression: Fmaj9 -> G6 -> Em9 -> Am9 | Dm9 -> G13 -> Cmaj9 -> C7sus4
    prog_a = [
        (41, [60, 64, 67, 69], [72, 76, 79, 81, 79, 76, 72, 69]),  # Fmaj9
        (43, [59, 62, 67, 71], [74, 79, 83, 81, 79, 74, 71, 74]),  # G6
        (40, [59, 62, 66, 71], [71, 74, 78, 79, 78, 74, 71, 67]),  # Em9
        (45, [60, 64, 67, 71], [72, 76, 81, 79, 76, 72, 69, 72]),  # Am9
    ]
    prog_b = [
        (38, [60, 64, 65, 69], [74, 77, 81, 79, 77, 74, 69, 72]),  # Dm9
        (43, [59, 64, 65, 69], [74, 76, 79, 81, 79, 76, 74, 71]),  # G13
        (36, [59, 62, 64, 67], [72, 76, 79, 83, 79, 76, 74, 72]),  # Cmaj9
        (36, [58, 62, 65, 69], [72, 74, 77, 79, 77, 74, 72, 69]),  # C9sus4 -> smoothly resolves back to Fmaj9!
    ]
    bars = prog_a + prog_b + prog_a + prog_b

    kick = synth_soft_kick(0.40)

    for b_idx, (bass_root, chord_midis, arp_midis) in enumerate(bars):
        b_start = b_idx * bar_s

        # 1. Lush sustained Rhodes electric piano chord pad
        wl, wr = synth_warm_rhodes([midi_to_hz(m) for m in chord_midis], bar_s * 0.96, velocity=0.34, tremolo_hz=2.4)
        add_stereo(mix_l, mix_r, b_start, wl, wr)

        # 2. Gentle warm sub-bass on beat 1 and beat 3
        sub1 = synth_sub_bass(midi_to_hz(bass_root), beat_s * 1.85, velocity=0.48, punch=0.22)
        sub2 = synth_sub_bass(midi_to_hz(bass_root + 7 if bass_root <= 41 else bass_root), beat_s * 1.75, velocity=0.40, punch=0.18)
        add_mono(mix_l, mix_r, b_start, sub1, pan=0.0)
        add_mono(mix_l, mix_r, b_start + 2.0 * beat_s, sub2, pan=0.0)

        # 3. Delicate thumb-kalimba arpeggio droplets (8th-note wonder sparkles)
        for eighth in range(8):
            if b_idx % 4 == 3 and eighth in (6, 7):
                continue  # Gentle breathing space at phrase ends
            mn = arp_midis[eighth]
            t_hit = b_start + eighth * 0.5 * beat_s
            vel = (0.22 if eighth in (0, 3, 6) else 0.15) * rng.uniform(0.9, 1.06)
            kal = synth_marimba_kalimba(midi_to_hz(mn), beat_s * 0.85, velocity=vel, kalimba_mode=True)
            pan = 0.34 * np.cos(eighth * 0.9 + b_idx * 0.5)
            add_mono(mix_l, mix_r, t_hit, kal, pan=pan)

        # 4. Soft heartbeat pulse & whispered shaker
        add_mono(mix_l, mix_r, b_start + 0.0 * beat_s, kick, pan=0.0)
        add_mono(mix_l, mix_r, b_start + 2.5 * beat_s, kick * 0.72, pan=0.0)
        for sixteenth in range(0, 16, 2):
            shk = synth_shaker(0.055, velocity=0.10 if sixteenth % 4 == 0 else 0.065, rng=rng)
            add_mono(mix_l, mix_r, b_start + sixteenth * 0.25 * beat_s, shk, pan=-0.2 if sixteenth % 4 else 0.2)

    return master_seamless_bgm(mix_l, mix_r, loop_samples, target_rms_db=-16.5)


# ---------------------------------------------------------------------------
# 4. Track 3: tense_unraveling.wav (116 BPM, 16 bars = 33.10s)
#    Focused suspense, ticking clockwork pulse & domino escalation
# ---------------------------------------------------------------------------

def build_tense_unraveling() -> np.ndarray:
    bpm = 116.0
    beat_s = 60.0 / bpm
    bar_s = 4.0 * beat_s
    n_bars = 16
    loop_dur = n_bars * bar_s
    loop_samples = int(round(loop_dur * SR))
    tail_samples = int(2.5 * SR)
    mix_l = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    mix_r = np.zeros(loop_samples + tail_samples, dtype=np.float64)
    rng = np.random.default_rng(303)

    # Focused investigative progression: Dm9 -> Bbmaj7#11 -> Gm9 -> A7sus4 / A7b9
    prog_a = [
        (38, [57, 62, 64, 69], [69, 74, 76, 74, 69, 74, 77, 74]),  # Dm(add9)
        (34, [58, 62, 65, 69], [69, 74, 76, 74, 69, 74, 77, 76]),  # Bbmaj7(#11)
        (43, [58, 62, 65, 69], [67, 74, 77, 74, 67, 74, 79, 77]),  # Gm9
        (45, [57, 61, 64, 67], [69, 73, 76, 74, 73, 69, 67, 69]),  # A7 -> resolves tightly to Dm
    ]
    prog_b = [
        (38, [57, 60, 65, 69], [74, 77, 81, 77, 74, 72, 69, 72]),  # Dm7
        (36, [60, 64, 67, 70], [72, 76, 79, 76, 72, 70, 67, 70]),  # C7
        (34, [58, 62, 65, 69], [70, 74, 77, 74, 70, 69, 65, 69]),  # Bbmaj7
        (45, [57, 62, 64, 68], [69, 74, 76, 77, 76, 73, 69, 67]),  # A7sus4 -> A7b9
    ]
    bars = prog_a + prog_a + prog_b + prog_a

    kick = synth_soft_kick(0.48)
    clock_a = synth_wood_tick(820.0, 0.17)
    clock_b = synth_wood_tick(615.0, 0.13)

    for b_idx, (bass_root, chord_midis, ostinato_midis) in enumerate(bars):
        b_start = b_idx * bar_s

        # 1. Dark atmospheric Rhodes fifths/ninths (warm low-mid suspense)
        wl, wr = synth_warm_rhodes([midi_to_hz(m - 12 if i == 0 else m) for i, m in enumerate(chord_midis)], bar_s * 0.92, velocity=0.27, tremolo_hz=2.8)
        add_stereo(mix_l, mix_r, b_start, wl, wr)

        # 2. Driving 8th-note muted bass pulse (classic Lemmino / investigative documentary drive)
        for eighth in range(8):
            vel = 0.50 if eighth in (0, 3, 6) else 0.30
            sub = synth_sub_bass(midi_to_hz(bass_root), beat_s * 0.44, velocity=vel, punch=0.38 if eighth == 0 else 0.15)
            add_mono(mix_l, mix_r, b_start + eighth * 0.5 * beat_s, sub, pan=0.0)

        # 3. Muted harp / pizzicato ostinato pattern
        for eighth in range(8):
            mn = ostinato_midis[eighth]
            t_hit = b_start + eighth * 0.5 * beat_s
            vel = (0.24 if eighth in (0, 2, 4, 6) else 0.17) * rng.uniform(0.92, 1.06)
            plk = synth_karplus_pluck(midi_to_hz(mn), beat_s * 0.52, velocity=vel, brightness=0.42, rng=rng)
            pan = 0.26 if eighth % 2 == 0 else -0.26
            add_mono(mix_l, mix_r, t_hit, plk, pan=pan)

        # 4. Ticking clockwork pulse on every quarter beat (alternating tick-tock!)
        add_mono(mix_l, mix_r, b_start + 0.0 * beat_s, kick, pan=0.0)
        add_mono(mix_l, mix_r, b_start + 2.0 * beat_s, kick * 0.85, pan=0.0)
        for q in range(4):
            tick = clock_a if q % 2 == 0 else clock_b
            add_mono(mix_l, mix_r, b_start + q * beat_s, tick, pan=-0.16 if q % 2 == 0 else 0.16)
        for eighth in range(8):
            shk = synth_shaker(0.05, velocity=0.085, rng=rng)
            add_mono(mix_l, mix_r, b_start + (eighth + 0.5) * 0.5 * beat_s, shk, pan=0.18 if eighth % 2 else -0.18)

    return master_seamless_bgm(mix_l, mix_r, loop_samples, target_rms_db=-16.5)


def main() -> None:
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    SFX_DIR.mkdir(parents=True, exist_ok=True)

    pop_wav = generate_popcat_pop()
    pop_path = SFX_DIR / "popcat_pop.wav"
    sf.write(str(pop_path), pop_wav, SR, subtype="PCM_16")
    print(f"Wrote {pop_path.name} ({len(pop_wav)/SR*1000:.1f} ms)")

    tracks = [
        ("playful_mischief.wav", build_playful_mischief),
        ("curious_wonder.wav", build_curious_wonder),
        ("tense_unraveling.wav", build_tense_unraveling),
    ]
    for filename, builder in tracks:
        stereo = builder()
        out_path = BGM_DIR / filename
        sf.write(str(out_path), stereo, SR, subtype="PCM_16")
        rms_db = 20.0 * np.log10(np.sqrt(np.mean(stereo ** 2)) + 1e-9)
        peak_db = 20.0 * np.log10(np.max(np.abs(stereo)) + 1e-9)
        seam_jump = float(np.max(np.abs(stereo[0] - stereo[-1])))
        print(
            f"Wrote {filename:22s} | dur={len(stereo)/SR:5.2f}s | RMS={rms_db:5.1f} dBFS | "
            f"peak={peak_db:5.1f} dBFS | loop_seam_delta={seam_jump:.5f}"
        )


if __name__ == "__main__":
    main()
