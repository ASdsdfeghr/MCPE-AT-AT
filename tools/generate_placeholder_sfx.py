#!/usr/bin/env python3
"""
Procedural SFX synthesizer for the Imperial AT-AT Walker add-on.

Generates clean, non-silent, lore-inspired sound effects in `resource_pack/sounds/atat/`
matching every entry in `resource_pack/sounds/sound_definitions.json`.
Encodes to `.ogg` (Vorbis) via `oggenc` or `ffmpeg` when available, with `.wav` fallback.
"""

from __future__ import annotations

import math
import random
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable, List

ROOT_DIR = Path(__file__).resolve().parent.parent
SOUNDS_DIR = ROOT_DIR / "resource_pack" / "sounds" / "atat"
SAMPLE_RATE = 22050


def clamp_f(v: float) -> float:
    return max(-0.98, min(0.98, v))


def lowpass(samples: List[float], alpha: float) -> List[float]:
    out = [0.0] * len(samples)
    y = 0.0
    for i, x in enumerate(samples):
        y += alpha * (x - y)
        out[i] = y
    return out


def synth_step_thud(seed: int, pitch_scale: float = 1.0) -> List[float]:
    """Heavy metallic footpad impact: sub-bass drop + mechanical clank + crunch."""
    rng = random.Random(seed)
    dur = 0.72
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # Sub-bass pitch drop 95 Hz -> 28 Hz
        freq = (28.0 + 68.0 * math.exp(-t * 11.0)) * pitch_scale
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        sub = math.sin(phase) * math.exp(-t * 4.8) * 0.85
        # Metallic plate clang
        clang = (
            math.sin(2 * math.pi * 165 * pitch_scale * t) * 0.25
            + math.sin(2 * math.pi * 248 * pitch_scale * t) * 0.18
        ) * math.exp(-t * 14.0)
        # Ground debris crunch noise
        crunch = (rng.uniform(-1.0, 1.0)) * math.exp(-t * 9.5) * 0.35
        raw[i] = clamp_f(sub + clang + crunch)
    return lowpass(raw, 0.42)


def synth_hydraulic_whine(seed: int, rising: bool = True) -> List[float]:
    """Heavy pneumatic/hydraulic leg servo whine + air hiss."""
    rng = random.Random(seed)
    dur = 0.85
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        u = t / dur
        env = math.sin(math.pi * u) ** 0.7
        f0 = 140.0 + (220.0 * u if rising else 220.0 * (1.0 - u))
        phase += 2.0 * math.pi * f0 / SAMPLE_RATE
        # Softened sawtooth-like servo tone
        tone = (math.sin(phase) * 0.5 + math.sin(2 * phase) * 0.22 + math.sin(3 * phase) * 0.1)
        hiss = rng.uniform(-1.0, 1.0) * 0.14
        raw[i] = clamp_f((tone * 0.55 + hiss) * env)
    return lowpass(raw, 0.30)


def synth_heavy_laser() -> List[float]:
    """Iconic MS-1 dual-tone heavy laser cannon blast: punchy downward FM chirp + bass kick."""
    rng = random.Random(101)
    dur = 0.62
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    p1 = p2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # Rapid frequency sweep 620 Hz -> 92 Hz
        f1 = 92.0 + 540.0 * math.exp(-t * 13.0)
        f2 = 54.0 + 180.0 * math.exp(-t * 9.0)
        p1 += 2.0 * math.pi * f1 / SAMPLE_RATE
        p2 += 2.0 * math.pi * f2 / SAMPLE_RATE
        mod = math.sin(2.0 * math.pi * 42.0 * t) * 0.65
        bolt = math.sin(p1 + mod) * math.exp(-t * 5.2) * 0.65
        boom = math.sin(p2) * math.exp(-t * 6.5) * 0.55
        crack = rng.uniform(-1.0, 1.0) * math.exp(-t * 24.0) * 0.35
        raw[i] = clamp_f(bolt + boom + crack)
    return lowpass(raw, 0.55)


def synth_light_laser() -> List[float]:
    """Crisp FF-4 / E-11 rapid-fire red blaster bolt pew."""
    rng = random.Random(202)
    dur = 0.26
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 190.0 + 1350.0 * math.exp(-t * 22.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        sig = (math.sin(phase) * 0.65 + math.sin(phase * 1.5) * 0.25) * math.exp(-t * 12.0)
        snap = rng.uniform(-1.0, 1.0) * math.exp(-t * 45.0) * 0.25
        raw[i] = clamp_f(sig + snap)
    return raw


def synth_armor_ricochet(seed: int, base_hz: float) -> List[float]:
    """Metallic durasteel armor clang + whining projectile ricochet."""
    rng = random.Random(seed)
    dur = 0.42
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # Up-then-down ricochet whine
        f_whine = base_hz * (1.0 + 0.45 * math.sin(math.pi * min(1.0, t / 0.25))) * math.exp(-t * 1.8)
        phase += 2.0 * math.pi * f_whine / SAMPLE_RATE
        whine = math.sin(phase) * math.exp(-t * 7.5) * 0.48
        # Inharmonic steel clang partials
        clang = (
            math.sin(2 * math.pi * 1120 * t) * 0.32
            + math.sin(2 * math.pi * 1790 * t) * 0.24
            + math.sin(2 * math.pi * 2630 * t) * 0.16
        ) * math.exp(-t * 18.0)
        spark = rng.uniform(-1.0, 1.0) * math.exp(-t * 32.0) * 0.25
        raw[i] = clamp_f(whine + clang + spark)
    return raw


def synth_crit_neck() -> List[float]:
    """Critical hit on exposed neck joint: metallic crunch + electrical arc crackle."""
    rng = random.Random(303)
    dur = 0.55
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        arc = math.sin(2 * math.pi * (900 + 400 * math.sin(2 * math.pi * 65 * t)) * t) * math.exp(-t * 6.5) * 0.42
        crunch = (math.sin(2 * math.pi * 140 * t) * 0.5 + rng.uniform(-1.0, 1.0) * 0.45) * math.exp(-t * 9.0)
        raw[i] = clamp_f(arc + crunch)
    return lowpass(raw, 0.62)


def synth_tow_cable_latch() -> List[float]:
    """Magnetic harpoon lock snap + taut steel cable zip."""
    rng = random.Random(404)
    dur = 0.36
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        f = 420.0 + 780.0 * (t / dur)
        phase += 2.0 * math.pi * f / SAMPLE_RATE
        zip_tone = math.sin(phase) * math.exp(-t * 8.0) * 0.45
        snap = (math.sin(2 * math.pi * 1480 * t) * 0.4 + rng.uniform(-1.0, 1.0) * 0.35) * math.exp(-t * 35.0)
        raw[i] = clamp_f(zip_tone + snap)
    return raw


def synth_collapse_crash() -> List[float]:
    """Catastrophic 22.5-block durasteel hull slamming into the ground."""
    rng = random.Random(505)
    dur = 1.85
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 24.0 + 62.0 * math.exp(-t * 3.5)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        rumble = math.sin(phase) * math.exp(-t * 1.9) * 0.80
        groan = (
            math.sin(2 * math.pi * (88 - 25 * t) * t) * 0.25
            + math.sin(2 * math.pi * (196 - 40 * t) * t) * 0.16
        ) * math.exp(-t * 2.4)
        debris = rng.uniform(-1.0, 1.0) * math.exp(-t * 2.6) * 0.55
        raw[i] = clamp_f(rumble + groan + debris)
    return lowpass(raw, 0.28)


def synth_explosion(seed: int, dur: float, bass_hz: float) -> List[float]:
    """Deep muffled internal explosion or final cockpit detonation."""
    rng = random.Random(seed)
    n = int(SAMPLE_RATE * dur)
    raw = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = bass_hz + (bass_hz * 2.4) * math.exp(-t * 6.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        boom = math.sin(phase) * math.exp(-t * (2.6 / dur)) * 0.78
        blast = rng.uniform(-1.0, 1.0) * math.exp(-t * (3.4 / dur)) * 0.62
        raw[i] = clamp_f(boom + blast)
    return lowpass(raw, 0.26)


def write_audio(base_name: str, samples: List[float], oggenc: str | None, ffmpeg: str | None) -> Path:
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    pcm = struct.pack("<" + "h" * len(samples), *(int(clamp_f(s) * 32767) for s in samples))

    if oggenc or ffmpeg:
        out_ogg = SOUNDS_DIR / f"{base_name}.ogg"
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            wav_tmp = Path(tf.name)
        try:
            with wave.open(str(wav_tmp), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(pcm)
            if oggenc:
                subprocess.run(
                    [oggenc, "-Q", "-q", "4", "-o", str(out_ogg), str(wav_tmp)],
                    check=True,
                )
            else:
                subprocess.run(
                    [ffmpeg, "-y", "-loglevel", "error", "-i", str(wav_tmp), "-c:a", "libvorbis", "-q:a", "4", str(out_ogg)],
                    check=True,
                )
        finally:
            wav_tmp.unlink(missing_ok=True)
        return out_ogg

    out_wav = SOUNDS_DIR / f"{base_name}.wav"
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return out_wav


def main() -> None:
    oggenc = shutil.which("oggenc")
    ffmpeg = shutil.which("ffmpeg")
    fmt = "OGG (Vorbis)" if (oggenc or ffmpeg) else "WAV (PCM fallback)"

    jobs: List[tuple[str, Callable[[], List[float]]]] = [
        ("step_thud_1", lambda: synth_step_thud(11, 1.00)),
        ("step_thud_2", lambda: synth_step_thud(22, 0.93)),
        ("hydraulic_whine_1", lambda: synth_hydraulic_whine(33, True)),
        ("hydraulic_whine_2", lambda: synth_hydraulic_whine(44, False)),
        ("heavy_laser", synth_heavy_laser),
        ("light_laser", synth_light_laser),
        ("armor_ricochet_1", lambda: synth_armor_ricochet(55, 1320.0)),
        ("armor_ricochet_2", lambda: synth_armor_ricochet(66, 1580.0)),
        ("armor_crit_neck", synth_crit_neck),
        ("tow_cable_latch", synth_tow_cable_latch),
        ("collapse_crash", synth_collapse_crash),
        ("explosion_chain", lambda: synth_explosion(707, 1.15, 34.0)),
        ("explosion_cockpit", lambda: synth_explosion(808, 2.20, 24.0)),
    ]

    for name, fn in jobs:
        out = write_audio(name, fn(), oggenc, ffmpeg)
        size_kb = out.stat().st_size / 1024.0
        print(f"[SFX] Generated {out.relative_to(ROOT_DIR)} ({size_kb:.1f} KiB, {fmt})")


if __name__ == "__main__":
    main()
